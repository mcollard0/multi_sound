#!/usr/bin/python3
"""
Test script to verify GUI imports and basic functionality
"""

import sys
import os
from pathlib import Path

# Add project to path
project_dir = Path(__file__).parent.absolute()
sys.path.insert(0, str(project_dir))

def test_imports():
    """Test that all required modules can be imported"""
    print("Testing imports...")
    
    try:
        import gi
        gi.require_version('Gtk', '3.0')
        from gi.repository import Gtk, GLib
        print("✓ GTK imports successful")
    except Exception as e:
        print(f"✗ GTK import failed: {e}")
        return False
    
    try:
        from src.device_discovery import DeviceDiscovery, AudioDevice
        from src.module_manager import ModuleManager
        from src.config import ConfigManager
        print("✓ Core module imports successful")
    except Exception as e:
        print(f"✗ Core module import failed: {e}")
        return False
    
    try:
        from gui.main_window import MultiSoundWindow
        print("✓ GUI module imports successful")
    except Exception as e:
        print(f"✗ GUI module import failed: {e}")
        return False
    
    return True

def test_basic_functionality():
    """Test basic functionality without GUI"""
    print("\\nTesting basic functionality...")
    
    try:
        from src.device_discovery import DeviceDiscovery
        discovery = DeviceDiscovery()
        devices = discovery.discover_devices()
        print(f"✓ Device discovery works: found {len(devices)} devices")
    except Exception as e:
        print(f"✗ Device discovery failed: {e}")
        return False
    
    try:
        from src.config import ConfigManager
        config_manager = ConfigManager()
        config = config_manager.load_config()
        print("✓ Configuration management works")
    except Exception as e:
        print(f"✗ Configuration management failed: {e}")
        return False
    
    try:
        from src.module_manager import ModuleManager
        module_manager = ModuleManager()
        status = module_manager.get_status()
        print(f"✓ Module manager works: {status}")
    except Exception as e:
        print(f"✗ Module manager failed: {e}")
        return False
    
    return True

def main():
    print("Multi-Sound GUI Test")
    print("===================")
    
    if not test_imports():
        print("\\nTest failed: Import errors")
        return False
    
    if not test_basic_functionality():
        print("\\nTest failed: Functionality errors") 
        return False
    
    print("\\n✓ All tests passed!")
    print("GUI should be ready to launch with: ./multisound-gui")
    return True

if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)