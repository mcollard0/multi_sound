#!/usr/bin/env python3
"""
Device Discovery Module for Multi-Sound

Discovers and manages audio sink devices for the multi-output splitter.
Supports both PipeWire and PulseAudio backends.
"""

import subprocess
import json
import re
import logging
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

class AudioServer(Enum):
    PIPEWIRE = "pipewire"
    PULSEAUDIO = "pulseaudio"
    UNKNOWN = "unknown"

@dataclass
class AudioDevice:
    """Represents an audio sink device"""
    id: str
    name: str
    description: str
    sample_rate: int
    channels: int
    is_virtual: bool = False
    is_monitor: bool = False
    is_available: bool = True
    server_type: AudioServer = AudioServer.UNKNOWN
    
    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'sample_rate': self.sample_rate,
            'channels': self.channels,
            'is_virtual': self.is_virtual,
            'is_monitor': self.is_monitor,
            'is_available': self.is_available,
            'server_type': self.server_type.value
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'AudioDevice':
        return cls(
            id=data['id'],
            name=data['name'],
            description=data['description'],
            sample_rate=data['sample_rate'],
            channels=data['channels'],
            is_virtual=data.get('is_virtual', False),
            is_monitor=data.get('is_monitor', False),
            is_available=data.get('is_available', True),
            server_type=AudioServer(data.get('server_type', 'unknown'))
        )

class DeviceDiscovery:
    """Audio device discovery and management"""
    
    def __init__(self):
        self.server_type = self._detect_audio_server()
        self._setup_commands()
        logger.info(f"Detected audio server: {self.server_type.value}")
    
    def _detect_audio_server(self) -> AudioServer:
        """Detect which audio server is running"""
        try:
            # Check for PipeWire
            result = subprocess.run(['pgrep', '-f', 'pipewire'], 
                                  capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                return AudioServer.PIPEWIRE
            
            # Check for PulseAudio
            result = subprocess.run(['pgrep', '-f', 'pulseaudio'], 
                                  capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                return AudioServer.PULSEAUDIO
                
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            logger.warning(f"Error detecting audio server: {e}")
        
        return AudioServer.UNKNOWN
    
    def _setup_commands(self):
        """Setup command-line tools based on detected server"""
        if self.server_type == AudioServer.PIPEWIRE:
            # Try pactl first (PipeWire compatibility), then pw-cli
            self.list_cmd = ['pactl', 'list', 'sinks']
            self.info_cmd = ['pactl', 'info']
        elif self.server_type == AudioServer.PULSEAUDIO:
            self.list_cmd = ['pactl', 'list', 'sinks']
            self.info_cmd = ['pactl', 'info']
        else:
            # Fallback commands
            self.list_cmd = ['pactl', 'list', 'sinks']
            self.info_cmd = ['pactl', 'info']
    
    def _run_command(self, cmd: List[str]) -> Optional[str]:
        """Run a command and return its output"""
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return result.stdout
            else:
                logger.warning(f"Command failed: {' '.join(cmd)}, error: {result.stderr}")
                return None
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            logger.error(f"Error running command {' '.join(cmd)}: {e}")
            return None
    
    def get_server_info(self) -> Dict:
        """Get audio server information"""
        output = self._run_command(self.info_cmd)
        if not output:
            return {}
        
        info = {}
        for line in output.split('\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                info[key.strip()] = value.strip()
        
        return info
    
    def discover_devices(self, include_monitors: bool = False, 
                        include_virtual: bool = True) -> List[AudioDevice]:
        """Discover available audio sink devices"""
        output = self._run_command(self.list_cmd)
        if not output:
            return []
        
        devices = []
        current_sink = {}
        
        for line in output.split('\n'):
            line = line.strip()
            
            if line.startswith('Sink #'):
                # Start of new sink, process previous one
                if current_sink:
                    device = self._parse_sink_info(current_sink)
                    if device and self._should_include_device(device, include_monitors, include_virtual):
                        devices.append(device)
                current_sink = {'raw_lines': [line]}
            elif current_sink:
                current_sink['raw_lines'].append(line)
        
        # Process last sink
        if current_sink:
            device = self._parse_sink_info(current_sink)
            if device and self._should_include_device(device, include_monitors, include_virtual):
                devices.append(device)
        
        logger.info(f"Discovered {len(devices)} audio devices")
        return devices
    
    def _parse_sink_info(self, sink_data: Dict) -> Optional[AudioDevice]:
        """Parse sink information from pactl output"""
        try:
            lines = sink_data['raw_lines']
            device_info = {}
            
            # Parse basic info
            for line in lines:
                if line.startswith('Name:'):
                    device_info['id'] = line.split(':', 1)[1].strip()
                elif line.startswith('Description:'):
                    device_info['description'] = line.split(':', 1)[1].strip()
                elif line.startswith('Sample Specification:'):
                    spec = line.split(':', 1)[1].strip()
                    device_info.update(self._parse_sample_spec(spec))
                elif 'device.class' in line and 'monitor' in line:
                    device_info['is_monitor'] = True
                elif 'virtual' in line.lower():
                    device_info['is_virtual'] = True
            
            if 'id' not in device_info:
                return None
            
            return AudioDevice(
                id=device_info['id'],
                name=device_info.get('description', device_info['id']),
                description=device_info.get('description', device_info['id']),
                sample_rate=device_info.get('sample_rate', 44100),
                channels=device_info.get('channels', 2),
                is_virtual=device_info.get('is_virtual', False),
                is_monitor=device_info.get('is_monitor', False),
                server_type=self.server_type
            )
            
        except Exception as e:
            logger.error(f"Error parsing sink info: {e}")
            return None
    
    def _parse_sample_spec(self, spec: str) -> Dict:
        """Parse sample specification string"""
        info = {}
        
        # Example: "s16le 2ch 44100Hz"
        parts = spec.split()
        for part in parts:
            if part.endswith('Hz'):
                try:
                    info['sample_rate'] = int(part[:-2])
                except ValueError:
                    pass
            elif part.endswith('ch'):
                try:
                    info['channels'] = int(part[:-2])
                except ValueError:
                    pass
        
        return info
    
    def _should_include_device(self, device: AudioDevice, 
                             include_monitors: bool, 
                             include_virtual: bool) -> bool:
        """Check if device should be included in results"""
        if device.is_monitor and not include_monitors:
            return False
        if device.is_virtual and not include_virtual:
            return False
        
        # Filter out our own virtual devices
        if 'multisound' in device.id.lower() or 'multi-sound' in device.description.lower():
            return False
        
        return True
    
    def get_device_by_id(self, device_id: str) -> Optional[AudioDevice]:
        """Get specific device by ID"""
        devices = self.discover_devices(include_monitors=True, include_virtual=True)
        for device in devices:
            if device.id == device_id:
                return device
        return None
    
    def is_device_available(self, device_id: str) -> bool:
        """Check if a device is currently available"""
        device = self.get_device_by_id(device_id)
        return device is not None and device.is_available

def main():
    """Test device discovery"""
    logging.basicConfig(level=logging.INFO)
    
    discovery = DeviceDiscovery()
    print(f"Audio Server: {discovery.server_type.value}")
    
    server_info = discovery.get_server_info()
    print("\\nServer Info:")
    for key, value in server_info.items():
        print(f"  {key}: {value}")
    
    devices = discovery.discover_devices()
    print(f"\\nFound {len(devices)} devices:")
    for device in devices:
        print(f"  {device.id}")
        print(f"    Name: {device.name}")
        print(f"    Description: {device.description}")
        print(f"    Sample Rate: {device.sample_rate}Hz")
        print(f"    Channels: {device.channels}")
        print(f"    Virtual: {device.is_virtual}")
        print(f"    Monitor: {device.is_monitor}")
        print()

if __name__ == '__main__':
    main()