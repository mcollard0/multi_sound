"""
Multi-Sound Python Package

Audio output splitting for Linux using LADSPA plugins.
"""

from .device_discovery import DeviceDiscovery, AudioDevice, AudioServer
from .module_manager import ModuleManager, ModuleLoadError

__version__ = "0.1.0"
__all__ = ['DeviceDiscovery', 'AudioDevice', 'AudioServer', 'ModuleManager', 'ModuleLoadError']