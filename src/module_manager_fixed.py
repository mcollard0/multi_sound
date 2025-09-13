#!/usr/bin/env python3
"""
Fixed Module Manager for Multi-Sound

This version works around PipeWire's LADSPA limitations by using
a simpler approach with just null sinks and loopbacks.
"""

import subprocess
import os
import time
import logging
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

try:
    from .device_discovery import DeviceDiscovery, AudioDevice, AudioServer
except ImportError:
    from device_discovery import DeviceDiscovery, AudioDevice, AudioServer

logger = logging.getLogger(__name__)

@dataclass
class ModuleInfo:
    """Information about a loaded module"""
    id: int
    name: str
    args: str
    
class ModuleLoadError(Exception):
    """Exception raised when module loading fails"""
    pass

class ModuleManagerFixed:
    """Fixed Module Manager that works without LADSPA"""
    
    def __init__(self):
        self.discovery = DeviceDiscovery()
        self.server_type = self.discovery.server_type
        self.loaded_modules: List[ModuleInfo] = []
        self.virtual_device_name = "multisound_virtual"
        
        logger.info(f"Fixed module manager initialized for {self.server_type.value}")
    
    def _run_pactl_command(self, args: List[str]) -> Tuple[bool, str]:
        """Run a pactl command and return (success, output)"""
        cmd = ['pactl'] + args
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            return result.returncode == 0, result.stdout if result.returncode == 0 else result.stderr
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            logger.error(f"Error running pactl command: {e}")
            return False, str(e)
    
    def _load_module(self, module_name: str, args: str = "") -> Optional[int]:
        """Load a PulseAudio/PipeWire module and return its ID"""
        success, output = self._run_pactl_command(['load-module', module_name] + args.split() if args else ['load-module', module_name])
        
        if success:
            try:
                module_id = int(output.strip())
                logger.info(f"Loaded module {module_name} with ID {module_id}")
                self.loaded_modules.append(ModuleInfo(module_id, module_name, args))
                return module_id
            except ValueError:
                logger.error(f"Could not parse module ID from output: {output}")
                return None
        else:
            logger.error(f"Failed to load module {module_name}: {output}")
            return None
    
    def _unload_module(self, module_id: int) -> bool:
        """Unload a module by ID"""
        success, output = self._run_pactl_command(['unload-module', str(module_id)])
        
        if success:
            logger.info(f"Unloaded module {module_id}")
            # Remove from loaded modules list
            self.loaded_modules = [m for m in self.loaded_modules if m.id != module_id]
            return True
        else:
            logger.error(f"Failed to unload module {module_id}: {output}")
            return False
    
    def _get_loaded_modules(self) -> List[Dict]:
        """Get list of currently loaded modules"""
        success, output = self._run_pactl_command(['list', 'modules'])
        
        if not success:
            logger.error("Failed to list modules")
            return []
        
        modules = []
        current_module = {}
        
        for line in output.split('\\n'):
            line = line.strip()
            if line.startswith('Module #'):
                if current_module:
                    modules.append(current_module)
                
                # Parse module ID
                try:
                    module_id = int(line.split('#')[1])
                    current_module = {'id': module_id}
                except (IndexError, ValueError):
                    current_module = {}
            elif current_module and line.startswith('Name:'):
                current_module['name'] = line.split(':', 1)[1].strip()
            elif current_module and line.startswith('Argument:'):
                current_module['args'] = line.split(':', 1)[1].strip()
        
        if current_module:
            modules.append(current_module)
        
        return modules
    
    def is_multisound_loaded(self) -> bool:
        """Check if multi-sound modules are currently loaded"""
        modules = self._get_loaded_modules()
        
        for module in modules:
            if module.get('args', '').find(self.virtual_device_name) != -1:
                return True
        
        return False
    
    def setup_virtual_device(self, target_devices: List[AudioDevice], 
                           volume: float = 1.0, enable_mask: int = 15) -> bool:
        """Setup virtual device and routing to target devices (simplified)"""
        
        if self.is_multisound_loaded():
            logger.warning("Multi-sound is already loaded, unloading first")
            self.cleanup_virtual_device()
        
        try:
            return self._setup_simple_device(target_devices, volume)
        except Exception as e:
            logger.error(f"Error setting up virtual device: {e}")
            # Cleanup on failure
            self.cleanup_virtual_device()
            return False
    
    def _setup_simple_device(self, target_devices: List[AudioDevice], volume: float) -> bool:
        """Setup simplified virtual device without LADSPA"""
        
        # Step 1: Create null sink (virtual device)
        null_sink_args = (f"sink_name={self.virtual_device_name} "
                         f"sink_properties=device.description='Multi-Sound Virtual Output' "
                         f"rate=48000 channels=2")
        
        null_sink_id = self._load_module('module-null-sink', null_sink_args)
        if not null_sink_id:
            raise ModuleLoadError("Failed to create virtual sink")
        
        logger.info("Virtual sink created successfully")
        
        # Step 2: Create loopbacks to each target device
        loopback_ids = []
        for i, device in enumerate(target_devices[:4]):  # Max 4 devices
            logger.info(f"Creating loopback to {device.name}")
            
            # Create loopback from virtual device monitor to target device
            loopback_args = (f"source={self.virtual_device_name}.monitor "
                           f"sink={device.id} "
                           f"channels=2 "
                           f"latency_msec=50 "
                           f"source_dont_move=true sink_dont_move=true")
            
            loopback_id = self._load_module('module-loopback', loopback_args)
            if loopback_id:
                loopback_ids.append(loopback_id)
                logger.info(f"✅ Created loopback to {device.name}")
            else:
                logger.warning(f"❌ Failed to create loopback to {device.name}")
        
        if not loopback_ids:
            raise ModuleLoadError("No loopbacks were created successfully")
        
        logger.info(f"🎉 Successfully setup virtual device with {len(loopback_ids)} outputs")
        return True
    
    def cleanup_virtual_device(self) -> bool:
        """Remove all multi-sound related modules"""
        if not self.loaded_modules:
            logger.info("No modules to clean up")
            return True
        
        # Unload modules in reverse order
        success = True
        for module in reversed(self.loaded_modules.copy()):
            if not self._unload_module(module.id):
                success = False
        
        self.loaded_modules.clear()
        
        # Also clean up any orphaned modules
        self._cleanup_orphaned_modules()
        
        logger.info("Virtual device cleanup completed")
        return success
    
    def _cleanup_orphaned_modules(self):
        """Clean up any modules that might have been missed"""
        modules = self._get_loaded_modules()
        
        for module in modules:
            args = module.get('args', '').lower()
            
            # Look for modules related to our virtual device
            if (self.virtual_device_name.lower() in args or
                'multi-sound' in args or
                'multisound' in args):
                
                logger.info(f"Cleaning up orphaned module {module['id']}: {module.get('name')}")
                self._unload_module(module['id'])
    
    def get_status(self) -> Dict:
        """Get current status of the multi-sound setup"""
        return {
            'loaded': self.is_multisound_loaded(),
            'server_type': self.server_type.value,
            'loaded_modules': len(self.loaded_modules),
            'virtual_device_name': self.virtual_device_name,
            'ladspa_plugin_available': False,  # We're not using LADSPA anymore
            'simplified_mode': True
        }

def main():
    """Test the fixed module manager"""
    logging.basicConfig(level=logging.INFO)
    
    try:
        manager = ModuleManagerFixed()
        status = manager.get_status()
        
        print("Fixed Module Manager Status:")
        for key, value in status.items():
            print(f"  {key}: {value}")
        
        # Test device discovery
        discovery = DeviceDiscovery()
        devices = discovery.discover_devices()
        
        if devices:
            print(f"\\nFound {len(devices)} devices:")
            for i, device in enumerate(devices[:3]):  # Show first 3
                print(f"  {i+1}. {device.name} ({device.id})")
        else:
            print("No audio devices found")
            
    except Exception as e:
        logger.error(f"Error in fixed module manager test: {e}")
        print(f"Error: {e}")

if __name__ == '__main__':
    main()