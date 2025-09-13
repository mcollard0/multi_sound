#!/usr/bin/env python3
"""
Configuration Management for Multi-Sound

Handles loading, saving, and managing configuration settings.
Uses XDG Base Directory specification for config file location.
"""

import json
import os
import logging
from typing import Dict, List, Optional, Any
from pathlib import Path
from dataclasses import dataclass, asdict
from enum import Enum

try:
    from .device_discovery import AudioDevice
except ImportError:
    from device_discovery import AudioDevice

logger = logging.getLogger(__name__)

@dataclass
class MultiSoundConfig:
    """Configuration settings for Multi-Sound"""
    # Device settings
    enabled_outputs: List[str]  # List of device IDs
    virtual_device_name: str
    
    # Audio settings
    volume: float
    enable_mask: int
    sample_rate: int
    buffer_size: int
    
    # UI settings
    window_width: int
    window_height: int
    show_monitors: bool
    show_virtual: bool
    
    # Advanced settings
    latency_ms: int
    auto_start: bool
    minimize_to_tray: bool
    
    @classmethod
    def default(cls) -> 'MultiSoundConfig':
        """Create default configuration"""
        return cls(
            enabled_outputs=[],
            virtual_device_name="Multi-Sound Virtual Output",
            volume=1.0,
            enable_mask=15,  # All 4 outputs enabled
            sample_rate=48000,
            buffer_size=1024,
            window_width=600,
            window_height=400,
            show_monitors=False,
            show_virtual=True,
            latency_ms=50,
            auto_start=False,
            minimize_to_tray=False
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'MultiSoundConfig':
        """Create from dictionary"""
        # Get default values for missing keys
        defaults = cls.default().to_dict()
        
        # Merge with provided data
        for key, value in data.items():
            if key in defaults:
                defaults[key] = value
        
        return cls(**defaults)
    
    def validate(self) -> List[str]:
        """Validate configuration and return list of errors"""
        errors = []
        
        if not isinstance(self.volume, (int, float)) or self.volume < 0 or self.volume > 2:
            errors.append("Volume must be between 0.0 and 2.0")
        
        if not isinstance(self.enable_mask, int) or self.enable_mask < 0 or self.enable_mask > 15:
            errors.append("Enable mask must be between 0 and 15")
        
        if not isinstance(self.sample_rate, int) or self.sample_rate not in [44100, 48000, 96000]:
            errors.append("Sample rate must be 44100, 48000, or 96000 Hz")
        
        if not isinstance(self.buffer_size, int) or self.buffer_size < 64 or self.buffer_size > 8192:
            errors.append("Buffer size must be between 64 and 8192 samples")
        
        if not isinstance(self.latency_ms, int) or self.latency_ms < 1 or self.latency_ms > 1000:
            errors.append("Latency must be between 1 and 1000 ms")
        
        return errors

class ConfigManager:
    """Manages Multi-Sound configuration"""
    
    def __init__(self, app_name: str = "multi-sound"):
        self.app_name = app_name
        self.config_dir = self._get_config_dir()
        self.config_file = self.config_dir / "config.json"
        
        # Ensure config directory exists
        self.config_dir.mkdir(parents=True, exist_ok=True)
        
        self._config = None
        logger.info(f"Config manager initialized: {self.config_file}")
    
    def _get_config_dir(self) -> Path:
        """Get XDG config directory"""
        xdg_config_home = os.environ.get('XDG_CONFIG_HOME')
        if xdg_config_home:
            config_dir = Path(xdg_config_home) / self.app_name
        else:
            config_dir = Path.home() / '.config' / self.app_name
        
        return config_dir
    
    def load_config(self) -> MultiSoundConfig:
        """Load configuration from file"""
        if self._config is not None:
            return self._config
        
        if not self.config_file.exists():
            logger.info("Config file not found, creating default configuration")
            self._config = MultiSoundConfig.default()
            self.save_config(self._config)
            return self._config
        
        try:
            with open(self.config_file, 'r') as f:
                data = json.load(f)
            
            self._config = MultiSoundConfig.from_dict(data)
            
            # Validate configuration
            errors = self._config.validate()
            if errors:
                logger.warning(f"Configuration validation errors: {errors}")
                # Use defaults for invalid values
                self._config = MultiSoundConfig.default()
                self.save_config(self._config)
            
            logger.info("Configuration loaded successfully")
            return self._config
            
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.error(f"Error loading configuration: {e}")
            logger.info("Using default configuration")
            self._config = MultiSoundConfig.default()
            return self._config
    
    def save_config(self, config: MultiSoundConfig) -> bool:
        """Save configuration to file"""
        try:
            # Validate before saving
            errors = config.validate()
            if errors:
                logger.error(f"Cannot save invalid configuration: {errors}")
                return False
            
            with open(self.config_file, 'w') as f:
                json.dump(config.to_dict(), f, indent=2, sort_keys=True)
            
            self._config = config
            logger.info("Configuration saved successfully")
            return True
            
        except (IOError, OSError) as e:
            logger.error(f"Error saving configuration: {e}")
            return False
    
    def get_config(self) -> MultiSoundConfig:
        """Get current configuration"""
        if self._config is None:
            return self.load_config()
        return self._config
    
    def update_config(self, **kwargs) -> bool:
        """Update specific configuration values"""
        config = self.get_config()
        
        # Update values
        for key, value in kwargs.items():
            if hasattr(config, key):
                setattr(config, key, value)
            else:
                logger.warning(f"Unknown configuration key: {key}")
        
        return self.save_config(config)
    
    def reset_config(self) -> bool:
        """Reset to default configuration"""
        default_config = MultiSoundConfig.default()
        return self.save_config(default_config)
    
    def export_config(self, file_path: Path) -> bool:
        """Export configuration to file"""
        try:
            config = self.get_config()
            with open(file_path, 'w') as f:
                json.dump(config.to_dict(), f, indent=2, sort_keys=True)
            logger.info(f"Configuration exported to {file_path}")
            return True
        except (IOError, OSError) as e:
            logger.error(f"Error exporting configuration: {e}")
            return False
    
    def import_config(self, file_path: Path) -> bool:
        """Import configuration from file"""
        try:
            with open(file_path, 'r') as f:
                data = json.load(f)
            
            config = MultiSoundConfig.from_dict(data)
            success = self.save_config(config)
            
            if success:
                logger.info(f"Configuration imported from {file_path}")
            
            return success
            
        except (IOError, OSError, json.JSONDecodeError) as e:
            logger.error(f"Error importing configuration: {e}")
            return False
    
    def get_recent_devices(self) -> List[str]:
        """Get recently used device IDs"""
        config = self.get_config()
        return config.enabled_outputs.copy()
    
    def add_recent_device(self, device_id: str) -> bool:
        """Add device to recent devices list"""
        config = self.get_config()
        
        if device_id not in config.enabled_outputs:
            config.enabled_outputs.append(device_id)
            
            # Keep only last 10 devices
            if len(config.enabled_outputs) > 10:
                config.enabled_outputs = config.enabled_outputs[-10:]
            
            return self.save_config(config)
        
        return True
    
    def remove_recent_device(self, device_id: str) -> bool:
        """Remove device from recent devices list"""
        config = self.get_config()
        
        if device_id in config.enabled_outputs:
            config.enabled_outputs.remove(device_id)
            return self.save_config(config)
        
        return True
    
    def get_config_file_path(self) -> Path:
        """Get path to configuration file"""
        return self.config_file

def main():
    """Test configuration management"""
    logging.basicConfig(level=logging.INFO)
    
    manager = ConfigManager()
    
    print(f"Config file: {manager.get_config_file_path()}")
    
    # Load configuration
    config = manager.load_config()
    print(f"\\nCurrent configuration:")
    for key, value in config.to_dict().items():
        print(f"  {key}: {value}")
    
    # Test validation
    print(f"\\nConfiguration validation:")
    errors = config.validate()
    if errors:
        print(f"  Errors: {errors}")
    else:
        print("  Configuration is valid")
    
    # Test updating configuration
    print(f"\\nUpdating volume to 0.8...")
    success = manager.update_config(volume=0.8)
    print(f"  Update success: {success}")
    
    updated_config = manager.get_config()
    print(f"  New volume: {updated_config.volume}")
    
    # Test recent devices
    print(f"\\nTesting recent devices...")
    manager.add_recent_device("test_device_1")
    manager.add_recent_device("test_device_2")
    recent = manager.get_recent_devices()
    print(f"  Recent devices: {recent}")

if __name__ == '__main__':
    main()