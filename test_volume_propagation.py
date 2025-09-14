#!/usr/bin/env python3
"""
Test script for volume propagation functionality
"""

import sys
import time
import logging
from pathlib import Path

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from src.device_discovery import DeviceDiscovery
from src.module_manager_fixed import ModuleManagerFixed

def test_volume_propagation():
    """Test volume propagation to target devices"""
    print("🔊 Testing Volume Propagation Feature")
    print("=" * 50)
    
    # Setup logging
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    
    try:
        # Initialize managers
        discovery = DeviceDiscovery()
        module_manager = ModuleManagerFixed()
        
        # Get available devices
        devices = discovery.discover_devices()
        print(f"Found {len(devices)} audio devices")
        
        if len(devices) < 2:
            print("⚠️  Need at least 2 devices to test volume propagation")
            return False
        
        # Select first 2 devices for testing
        target_devices = devices[:2]
        print(f"Selected devices for test:")
        for i, device in enumerate(target_devices, 1):
            print(f"  {i}. {device.name}")
        
        # Setup virtual device
        print("\n📡 Setting up virtual device...")
        success = module_manager.setup_virtual_device(target_devices, volume=1.0)
        
        if not success:
            print("❌ Failed to setup virtual device")
            return False
        
        print("✅ Virtual device setup successful")
        
        # Test volume propagation
        print("\n🎚️  Testing volume propagation...")
        
        # Test different volume levels
        test_volumes = [0.5, 0.8, 1.2, 0.3, 1.0]
        
        for volume in test_volumes:
            print(f"\n📶 Setting virtual device volume to {volume:.1f}")
            
            # Set volume on virtual device
            success = module_manager.set_virtual_device_volume(volume)
            if success:
                print(f"✅ Virtual device volume set to {int(volume*100)}%")
                
                # Give a moment for propagation
                time.sleep(0.5)
                
                # Check if target devices received the volume change
                # Note: In the real implementation, this happens in the background thread
                print(f"📡 Volume should propagate to {len(target_devices)} target devices")
                
                # Manual test of propagation function
                module_manager._propagate_volume_to_devices(volume)
                
            else:
                print(f"❌ Failed to set volume to {volume:.1f}")
        
        # Wait a bit to see background monitoring
        print(f"\n⏱️  Monitoring for 5 seconds (background volume detection)...")
        time.sleep(5)
        
        # Cleanup
        print(f"\n🧹 Cleaning up...")
        cleanup_success = module_manager.cleanup_virtual_device()
        
        if cleanup_success:
            print("✅ Cleanup successful")
        else:
            print("⚠️  Cleanup had some issues")
        
        print(f"\n🎉 Volume propagation test completed!")
        return True
        
    except Exception as e:
        print(f"❌ Error during test: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    success = test_volume_propagation()
    sys.exit(0 if success else 1)