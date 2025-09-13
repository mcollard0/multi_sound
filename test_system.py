#!/usr/bin/python3
"""
Multi-Sound System Integration Test

Comprehensive test of the entire multi-sound system including
LADSPA plugin, module management, device discovery, and virtual device setup.
"""

import sys
import os
import time
import subprocess
from pathlib import Path
from typing import List

# Add project to path
project_dir = Path(__file__).parent.absolute()
sys.path.insert(0, str(project_dir))

from src.device_discovery import DeviceDiscovery, AudioDevice
from src.module_manager import ModuleManager, ModuleLoadError
from src.config import ConfigManager

class SystemTester:
    """Comprehensive system tester"""
    
    def __init__(self):
        print("🔧 Multi-Sound System Integration Test")
        print("=====================================")
        
        self.discovery = DeviceDiscovery()
        self.config_manager = ConfigManager()
        
        try:
            self.module_manager = ModuleManager()
        except ModuleLoadError as e:
            print(f"❌ Module manager initialization failed: {e}")
            sys.exit(1)
        
        self.test_results = []
    
    def run_test(self, test_name: str, test_func):
        """Run a test and record results"""
        print(f"\\n🧪 Testing: {test_name}")
        print("-" * (len(test_name) + 12))
        
        try:
            result = test_func()
            if result:
                print(f"✅ {test_name}: PASSED")
                self.test_results.append((test_name, True, None))
            else:
                print(f"❌ {test_name}: FAILED")
                self.test_results.append((test_name, False, "Test returned False"))
        except Exception as e:
            print(f"❌ {test_name}: ERROR - {e}")
            self.test_results.append((test_name, False, str(e)))
    
    def test_ladspa_plugin(self) -> bool:
        """Test LADSPA plugin availability and analysis"""
        plugin_path = Path.home() / '.ladspa' / 'multi_output_ladspa.so'
        
        if not plugin_path.exists():
            print(f"LADSPA plugin not found at {plugin_path}")
            return False
        
        print(f"LADSPA plugin found at: {plugin_path}")
        
        # Test plugin analysis
        try:
            result = subprocess.run(
                ['analyseplugin', str(plugin_path)],
                capture_output=True, text=True, timeout=10
            )
            
            if result.returncode == 0 and 'Multi-Output Audio Splitter' in result.stdout:
                print("LADSPA plugin analysis successful")
                return True
            else:
                print(f"LADSPA plugin analysis failed: {result.stderr}")
                return False
                
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            print(f"Could not run analyseplugin: {e}")
            return False
    
    def test_device_discovery(self) -> bool:
        """Test device discovery functionality"""
        devices = self.discovery.discover_devices()
        
        if not devices:
            print("No audio devices found")
            return False
        
        print(f"Found {len(devices)} audio devices:")
        for i, device in enumerate(devices[:5], 1):  # Show first 5
            print(f"  {i}. {device.name}")
            print(f"     ID: {device.id}")
            print(f"     Rate: {device.sample_rate}Hz, Channels: {device.channels}")
            if device.is_virtual:
                print("     Type: Virtual")
            if device.is_monitor:
                print("     Type: Monitor")
        
        return True
    
    def test_audio_server_detection(self) -> bool:
        """Test audio server detection"""
        server_type = self.discovery.server_type
        server_info = self.discovery.get_server_info()
        
        print(f"Audio server type: {server_type.value}")
        print(f"Server info: {len(server_info)} properties")
        
        if server_info:
            server_name = server_info.get('Server Name', 'Unknown')
            print(f"Server name: {server_name}")
        
        return server_type.value != 'unknown'
    
    def test_configuration_system(self) -> bool:
        """Test configuration management"""
        # Test saving and loading
        original_volume = self.config_manager.get_config().volume
        
        # Update config
        success = self.config_manager.update_config(volume=0.75)
        if not success:
            print("Failed to update configuration")
            return False
        
        # Reload config
        new_config = self.config_manager.load_config()
        if new_config.volume != 0.75:
            print(f"Configuration not persisted correctly: {new_config.volume}")
            return False
        
        # Restore original
        self.config_manager.update_config(volume=original_volume)
        
        print("Configuration system working correctly")
        return True
    
    def test_module_management_dry_run(self) -> bool:
        """Test module management without actually loading"""
        status = self.module_manager.get_status()
        
        print(f"Module manager status: {status}")
        
        # Check if already loaded
        is_loaded = self.module_manager.is_multisound_loaded()
        print(f"Multi-sound currently loaded: {is_loaded}")
        
        # Test module listing
        try:
            modules = self.module_manager._get_loaded_modules()
            print(f"Currently loaded modules: {len(modules)}")
            return True
        except Exception as e:
            print(f"Failed to list modules: {e}")
            return False
    
    def test_virtual_device_setup_simulation(self) -> bool:
        """Test virtual device setup (simulation only)"""
        # Get available devices
        devices = self.discovery.discover_devices()
        if not devices:
            print("No devices available for testing")
            return False
        
        # Select first 2 devices for simulation
        test_devices = devices[:2]
        print(f"Would set up virtual device with {len(test_devices)} outputs:")
        
        for i, device in enumerate(test_devices, 1):
            print(f"  Output {i}: {device.name}")
        
        # Calculate enable mask
        enable_mask = sum(1 << i for i in range(len(test_devices)))
        print(f"Enable mask would be: {enable_mask} (binary: {bin(enable_mask)})")
        
        return True
    
    def test_error_handling(self) -> bool:
        """Test error handling in various scenarios"""
        print("Testing error handling...")
        
        # Test with non-existent device
        non_existent_device = self.discovery.get_device_by_id("non_existent_device_12345")
        if non_existent_device is not None:
            print("Error: Non-existent device was found")
            return False
        print("✓ Non-existent device correctly returns None")
        
        # Test invalid configuration
        invalid_config_data = {"volume": "invalid_value", "enable_mask": -1}
        try:
            from src.config import MultiSoundConfig
            config = MultiSoundConfig.from_dict(invalid_config_data)
            errors = config.validate()
            if not errors:
                print("Error: Invalid configuration was not caught")
                return False
            print(f"✓ Invalid configuration correctly detected: {len(errors)} errors")
        except Exception as e:
            print(f"Error in configuration validation test: {e}")
            return False
        
        return True
    
    def test_performance_benchmarks(self) -> bool:
        """Test basic performance characteristics"""
        print("Running performance benchmarks...")
        
        # Device discovery performance
        start_time = time.time()
        for _ in range(5):
            devices = self.discovery.discover_devices()
        discovery_time = (time.time() - start_time) / 5
        
        print(f"Average device discovery time: {discovery_time:.3f}s")
        if discovery_time > 2.0:
            print("⚠️  Device discovery seems slow")
        
        # Configuration load/save performance
        start_time = time.time()
        for _ in range(10):
            config = self.config_manager.load_config()
            self.config_manager.save_config(config)
        config_time = (time.time() - start_time) / 10
        
        print(f"Average config load/save time: {config_time:.4f}s")
        if config_time > 0.1:
            print("⚠️  Configuration operations seem slow")
        
        return True
    
    def interactive_load_test(self) -> bool:
        """Interactive test that actually loads the multi-sound system"""
        print("\\n🚨 INTERACTIVE LOAD TEST")
        print("This test will actually load the multi-sound system!")
        print("It will create virtual devices and audio routing.")
        
        response = input("Do you want to proceed with the load test? (y/N): ").strip().lower()
        
        if response != 'y':
            print("Skipping interactive load test")
            return True  # Not a failure, just skipped
        
        # Get devices for testing
        devices = self.discovery.discover_devices()
        if len(devices) < 1:
            print("❌ Need at least 1 device for load test")
            return False
        
        # Select devices
        print("\\nAvailable devices:")
        for i, device in enumerate(devices):
            print(f"  {i}: {device.name}")
        
        try:
            selected_indices = input("Enter device numbers to use (comma-separated, max 4): ").strip()
            if not selected_indices:
                selected_indices = "0"  # Default to first device
            
            indices = [int(x.strip()) for x in selected_indices.split(',')]
            selected_devices = [devices[i] for i in indices if 0 <= i < len(devices)]
            
            if not selected_devices:
                print("❌ No valid devices selected")
                return False
            
            print(f"\\nSelected {len(selected_devices)} devices for testing")
            
            # Load the system
            print("Loading multi-sound system...")
            enable_mask = sum(1 << i for i in range(len(selected_devices)))
            
            success = self.module_manager.setup_virtual_device(
                selected_devices, 
                volume=1.0,
                enable_mask=enable_mask
            )
            
            if not success:
                print("❌ Failed to load multi-sound system")
                return False
            
            print("✅ Multi-sound system loaded successfully!")
            
            # Wait a moment
            print("System is now active. Test your audio...")
            input("Press Enter when you're done testing...")
            
            # Unload
            print("Unloading multi-sound system...")
            cleanup_success = self.module_manager.cleanup_virtual_device()
            
            if cleanup_success:
                print("✅ Multi-sound system unloaded successfully!")
                return True
            else:
                print("⚠️  Multi-sound system unload may have had issues")
                return False
                
        except (ValueError, IndexError, KeyboardInterrupt) as e:
            print(f"❌ Load test failed: {e}")
            # Try to cleanup
            try:
                self.module_manager.cleanup_virtual_device()
            except:
                pass
            return False
    
    def run_all_tests(self, include_interactive: bool = False):
        """Run all system tests"""
        print(f"Starting system tests at {time.strftime('%Y-%m-%d %H:%M:%S')}")
        
        # Core functionality tests
        self.run_test("LADSPA Plugin", self.test_ladspa_plugin)
        self.run_test("Device Discovery", self.test_device_discovery)
        self.run_test("Audio Server Detection", self.test_audio_server_detection)
        self.run_test("Configuration System", self.test_configuration_system)
        self.run_test("Module Management", self.test_module_management_dry_run)
        self.run_test("Virtual Device Simulation", self.test_virtual_device_setup_simulation)
        self.run_test("Error Handling", self.test_error_handling)
        self.run_test("Performance Benchmarks", self.test_performance_benchmarks)
        
        # Interactive test
        if include_interactive:
            self.run_test("Interactive Load Test", self.interactive_load_test)
        
        # Print results
        self.print_summary()
    
    def print_summary(self):
        """Print test results summary"""
        print("\\n" + "=" * 60)
        print("🏁 TEST RESULTS SUMMARY")
        print("=" * 60)
        
        passed = sum(1 for _, success, _ in self.test_results if success)
        total = len(self.test_results)
        
        print(f"Passed: {passed}/{total} tests")
        
        if passed == total:
            print("\\n🎉 ALL TESTS PASSED! 🎉")
            print("Multi-Sound system is ready for use!")
        else:
            print("\\n❌ Some tests failed:")
            for name, success, error in self.test_results:
                if not success:
                    print(f"  • {name}: {error}")
        
        print("\\n📋 Individual Test Results:")
        for name, success, _ in self.test_results:
            status = "✅ PASS" if success else "❌ FAIL"
            print(f"  {status} {name}")
        
        return passed == total

def main():
    """Main test runner"""
    tester = SystemTester()
    
    # Check if interactive mode requested
    interactive = '--interactive' in sys.argv or '-i' in sys.argv
    
    success = tester.run_all_tests(include_interactive=interactive)
    
    if success:
        print("\\n🚀 You can now launch the GUI with: ./multisound-gui")
    
    return 0 if success else 1

if __name__ == '__main__':
    try:
        exit_code = main()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\\n\\n⚠️  Test interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\\n\\n💥 Test runner error: {e}")
        sys.exit(1)