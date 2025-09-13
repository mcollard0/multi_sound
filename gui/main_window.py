#!/usr/bin/env python3
"""
Multi-Sound GTK GUI Application

Main window implementation with NoiseTorch-style interface for device
selection, control, and status monitoring.
"""

import sys
import os
import logging
import threading
import time
from typing import List, Dict, Optional
from pathlib import Path

# Add src directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GLib', '2.0')

from gi.repository import Gtk, Gdk, GLib, GObject

try:
    from src.device_discovery import DeviceDiscovery, AudioDevice, AudioServer
    from src.module_manager_fixed import ModuleManagerFixed as ModuleManager, ModuleLoadError
    from src.config import ConfigManager, MultiSoundConfig
except ImportError:
    from device_discovery import DeviceDiscovery, AudioDevice, AudioServer
    from module_manager_fixed import ModuleManagerFixed as ModuleManager, ModuleLoadError
    from config import ConfigManager, MultiSoundConfig

logger = logging.getLogger(__name__)

class MultiSoundWindow(Gtk.Window):
    """Main application window"""
    
    def __init__(self):
        super().__init__(title="Multi-Sound Audio Splitter")
        
        # Initialize managers
        self.config_manager = ConfigManager()
        self.config = self.config_manager.load_config()
        
        try:
            self.module_manager = ModuleManager()
            self.device_discovery = DeviceDiscovery()
        except ModuleLoadError as e:
            self._show_error_dialog("Initialization Error", str(e))
            sys.exit(1)
        
        # State variables
        self.is_loaded = False
        self.selected_devices: List[AudioDevice] = []
        self.device_checkboxes: Dict[str, Gtk.CheckButton] = {}
        self.status_timeout_id = None
        
        # Setup window
        self._setup_window()
        self._setup_ui()
        self._load_initial_state()
        
        # Start status updates
        self._start_status_updates()
        
        # Setup volume monitoring callback
        self.module_manager.set_volume_callback(self._on_volume_changed_externally)
        
        logger.info("Multi-Sound GUI initialized")
    
    def _setup_window(self):
        """Configure window properties"""
        self.set_default_size(
            self.config.window_width, 
            self.config.window_height
        )
        self.set_resizable(True)
        self.set_border_width(10)
        
        # Set window icon (if available)
        icon_path = Path(__file__).parent.parent / 'assets' / 'icon.png'
        if icon_path.exists():
            self.set_icon_from_file(str(icon_path))
        
        # Connect window events
        self.connect('delete-event', self._on_window_delete)
        self.connect('destroy', Gtk.main_quit)
    
    def _setup_ui(self):
        """Create and layout UI components"""
        # Main vertical box
        main_vbox = Gtk.VBox(spacing=10)
        self.add(main_vbox)
        
        # Title and status area
        self._create_header_area(main_vbox)
        
        # Control buttons area
        self._create_control_area(main_vbox)
        
        # Settings area  
        self._create_settings_area(main_vbox)
        
        # Device selection area
        self._create_device_area(main_vbox)
        
        # Status area
        self._create_status_area(main_vbox)
        
        self.show_all()
    
    def _create_header_area(self, parent):
        """Create header with title and status"""
        header_box = Gtk.HBox(spacing=10)
        parent.pack_start(header_box, False, False, 0)
        
        # Title
        title_label = Gtk.Label()
        title_label.set_markup("<b>Multi-Sound Audio Splitter</b>")
        title_label.set_halign(Gtk.Align.START)
        header_box.pack_start(title_label, True, True, 0)
        
        # Status indicator
        self.status_label = Gtk.Label("Inactive")
        self.status_label.set_halign(Gtk.Align.END)
        header_box.pack_start(self.status_label, False, False, 0)
        
        # Server info
        server_info = self.device_discovery.get_server_info()
        server_name = server_info.get('Server Name', 'Unknown Audio Server')
        
        info_label = Gtk.Label(f"Audio Server: {server_name}")
        info_label.set_halign(Gtk.Align.CENTER)
        parent.pack_start(info_label, False, False, 0)
    
    def _create_control_area(self, parent):
        """Create load/unload control buttons"""
        control_box = Gtk.HBox(spacing=10)
        parent.pack_start(control_box, False, False, 0)
        
        # Load button
        self.load_button = Gtk.Button("Load Multi-Sound")
        self.load_button.set_size_request(150, 40)
        self.load_button.connect('clicked', self._on_load_clicked)
        control_box.pack_start(self.load_button, True, True, 0)
        
        # Unload button
        self.unload_button = Gtk.Button("Unload Multi-Sound")
        self.unload_button.set_size_request(150, 40)
        self.unload_button.set_sensitive(False)
        self.unload_button.connect('clicked', self._on_unload_clicked)
        control_box.pack_start(self.unload_button, True, True, 0)
    
    def _create_settings_area(self, parent):
        """Create settings controls"""
        settings_frame = Gtk.Frame(label="Settings")
        parent.pack_start(settings_frame, False, False, 0)
        
        settings_vbox = Gtk.VBox(spacing=5)
        settings_vbox.set_border_width(10)
        settings_frame.add(settings_vbox)
        
        # Volume control
        volume_box = Gtk.HBox(spacing=10)
        settings_vbox.pack_start(volume_box, False, False, 0)
        
        volume_label = Gtk.Label("Volume:")
        volume_label.set_size_request(80, -1)
        volume_box.pack_start(volume_label, False, False, 0)
        
        self.volume_scale = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0.0, 2.0, 0.1
        )
        self.volume_scale.set_value(self.config.volume)
        self.volume_scale.set_digits(1)
        self.volume_scale.connect('value-changed', self._on_volume_changed)
        volume_box.pack_start(self.volume_scale, True, True, 0)
        
        volume_value_label = Gtk.Label(f"{self.config.volume:.1f}")
        self.volume_value_label = volume_value_label
        volume_box.pack_start(volume_value_label, False, False, 0)
        
        # Show options
        options_box = Gtk.HBox(spacing=20)
        settings_vbox.pack_start(options_box, False, False, 0)
        
        self.show_monitors_check = Gtk.CheckButton("Show Monitor Sources")
        self.show_monitors_check.set_active(self.config.show_monitors)
        self.show_monitors_check.connect('toggled', self._on_show_monitors_toggled)
        options_box.pack_start(self.show_monitors_check, False, False, 0)
        
        self.show_virtual_check = Gtk.CheckButton("Show Virtual Devices")
        self.show_virtual_check.set_active(self.config.show_virtual)
        self.show_virtual_check.connect('toggled', self._on_show_virtual_toggled)
        options_box.pack_start(self.show_virtual_check, False, False, 0)
    
    def _create_device_area(self, parent):
        """Create device selection area"""
        device_frame = Gtk.Frame(label="Select Output Devices")
        parent.pack_start(device_frame, True, True, 0)
        
        # Scrollable device list
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(200)
        device_frame.add(scrolled)
        
        self.device_listbox = Gtk.ListBox()
        self.device_listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        scrolled.add(self.device_listbox)
        
        # Refresh devices button
        refresh_box = Gtk.HBox()
        parent.pack_start(refresh_box, False, False, 0)
        
        refresh_button = Gtk.Button("Refresh Devices")
        refresh_button.connect('clicked', self._on_refresh_devices)
        refresh_box.pack_start(refresh_button, False, False, 0)
        
        # Device count label
        self.device_count_label = Gtk.Label("0 devices found")
        refresh_box.pack_end(self.device_count_label, False, False, 0)
    
    def _create_status_area(self, parent):
        """Create status information area"""
        status_frame = Gtk.Frame(label="Status")
        parent.pack_start(status_frame, False, False, 0)
        
        status_grid = Gtk.Grid()
        status_grid.set_border_width(10)
        status_grid.set_row_spacing(5)
        status_grid.set_column_spacing(10)
        status_frame.add(status_grid)
        
        # Status labels
        labels = [
            ("State:", "state_value"),
            ("Selected Devices:", "devices_value"),
            ("Audio Server:", "server_value"),
            ("LADSPA Plugin:", "plugin_value")
        ]
        
        for i, (label_text, attr_name) in enumerate(labels):
            label = Gtk.Label(label_text)
            label.set_halign(Gtk.Align.START)
            status_grid.attach(label, 0, i, 1, 1)
            
            value_label = Gtk.Label("Unknown")
            value_label.set_halign(Gtk.Align.START)
            status_grid.attach(value_label, 1, i, 1, 1)
            setattr(self, attr_name, value_label)
    
    def _load_initial_state(self):
        """Load initial device list and state"""
        self._refresh_devices()
        self._update_ui_state()
    
    def _refresh_devices(self):
        """Refresh the list of available devices"""
        try:
            # Clear current device list
            for child in self.device_listbox.get_children():
                self.device_listbox.remove(child)
            self.device_checkboxes.clear()
            
            # Get devices
            devices = self.device_discovery.discover_devices(
                include_monitors=self.config.show_monitors,
                include_virtual=self.config.show_virtual
            )
            
            # Create device rows
            for device in devices:
                self._create_device_row(device)
            
            # Update device count
            self.device_count_label.set_text(f"{len(devices)} devices found")
            
            # Restore selected devices from config
            self._restore_device_selection()
            
        except Exception as e:
            logger.error(f"Error refreshing devices: {e}")
            self._show_error_dialog("Device Discovery Error", str(e))
    
    def _create_device_row(self, device: AudioDevice):
        """Create a device selection row"""
        row = Gtk.ListBoxRow()
        row.set_selectable(False)
        
        hbox = Gtk.HBox(spacing=10)
        hbox.set_border_width(5)
        row.add(hbox)
        
        # Checkbox
        checkbox = Gtk.CheckButton()
        checkbox.connect('toggled', self._on_device_toggled, device)
        self.device_checkboxes[device.id] = checkbox
        hbox.pack_start(checkbox, False, False, 0)
        
        # Device info
        info_vbox = Gtk.VBox(spacing=2)
        hbox.pack_start(info_vbox, True, True, 0)
        
        # Device name
        name_label = Gtk.Label(device.name)
        name_label.set_halign(Gtk.Align.START)
        name_label.set_markup(f"<b>{device.name}</b>")
        info_vbox.pack_start(name_label, False, False, 0)
        
        # Device details
        details = f"{device.sample_rate}Hz, {device.channels}ch"
        if device.is_virtual:
            details += " (Virtual)"
        if device.is_monitor:
            details += " (Monitor)"
        
        details_label = Gtk.Label(details)
        details_label.set_halign(Gtk.Align.START)
        details_label.set_markup(f"<small>{details}</small>")
        info_vbox.pack_start(details_label, False, False, 0)
        
        self.device_listbox.add(row)
        row.show_all()
    
    def _restore_device_selection(self):
        """Restore device selection from configuration"""
        for device_id in self.config.enabled_outputs:
            if device_id in self.device_checkboxes:
                self.device_checkboxes[device_id].set_active(True)
    
    def _start_status_updates(self):
        """Start periodic status updates"""
        def update_status():
            self._update_status_labels()
            return True  # Continue timeout
        
        # Update every 2 seconds
        self.status_timeout_id = GLib.timeout_add(2000, update_status)
    
    def _update_ui_state(self):
        """Update UI elements based on current state"""
        self.is_loaded = self.module_manager.is_multisound_loaded()
        
        # Update buttons
        self.load_button.set_sensitive(not self.is_loaded)
        self.unload_button.set_sensitive(self.is_loaded)
        
        # Update status label
        if self.is_loaded:
            selected_count = len(self.selected_devices)
            if selected_count > 0:
                self.status_label.set_markup('<span color="green"><b>Active</b></span>')
            else:
                self.status_label.set_markup('<span color="orange"><b>Loaded (No Devices)</b></span>')
        else:
            selected_count = len([cb for cb in self.device_checkboxes.values() if cb.get_active()])
            if selected_count > 0:
                self.status_label.set_markup('<span color="red"><b>Inactive</b></span>')
            else:
                self.status_label.set_markup('<span color="gray"><b>No Selection</b></span>')
    
    def _update_status_labels(self):
        """Update status information labels"""
        # State
        if self.is_loaded:
            state_text = f"Loaded ({len(self.selected_devices)} outputs)"
        else:
            state_text = "Not Loaded"
        self.state_value.set_text(state_text)
        
        # Selected devices
        selected_count = len([cb for cb in self.device_checkboxes.values() if cb.get_active()])
        self.devices_value.set_text(f"{selected_count} selected")
        
        # Audio server
        self.server_value.set_text(self.device_discovery.server_type.value.title())
        
        # LADSPA plugin status
        status = self.module_manager.get_status()
        if status.get('simplified_mode', False):
            plugin_text = "Simplified Mode (No LADSPA)"
        else:
            plugin_text = "Available" if status['ladspa_plugin_available'] else "Missing"
        self.plugin_value.set_text(plugin_text)
    
    # Event handlers
    def _on_load_clicked(self, button):
        """Handle load button click"""
        selected_device_ids = [
            device_id for device_id, checkbox in self.device_checkboxes.items()
            if checkbox.get_active()
        ]
        
        if not selected_device_ids:
            self._show_error_dialog("No Devices Selected", 
                                   "Please select at least one output device.")
            return
        
        if len(selected_device_ids) > 4:
            self._show_error_dialog("Too Many Devices", 
                                   "Maximum 4 output devices are supported.")
            return
        
        # Immediately update UI to show loading state
        self.load_button.set_sensitive(False)
        self.unload_button.set_sensitive(False)
        self.load_button.set_label("Loading...")
        self.status_label.set_markup('<span color="blue"><b>Loading...</b></span>')
        
        # Get device objects
        all_devices = self.device_discovery.discover_devices(
            include_monitors=True, include_virtual=True
        )
        device_dict = {d.id: d for d in all_devices}
        
        selected_devices = [device_dict[device_id] for device_id in selected_device_ids 
                           if device_id in device_dict]
        
        # Show loading dialog
        loading_dialog = self._create_loading_dialog("Loading Multi-Sound...")
        
        def load_in_thread():
            try:
                # Calculate enable mask
                enable_mask = sum(1 << i for i in range(len(selected_devices)))
                
                success = self.module_manager.setup_virtual_device(
                    selected_devices, 
                    volume=self.config.volume,
                    enable_mask=enable_mask
                )
                
                GLib.idle_add(lambda: self._on_load_completed(success, selected_devices, loading_dialog))
                
            except Exception as e:
                GLib.idle_add(lambda: self._on_load_error(str(e), loading_dialog))
        
        threading.Thread(target=load_in_thread, daemon=True).start()
    
    def _on_unload_clicked(self, button):
        """Handle unload button click"""
        # Immediately update UI to show unloading state
        self.load_button.set_sensitive(False)
        self.unload_button.set_sensitive(False)
        self.unload_button.set_label("Unloading...")
        self.status_label.set_markup('<span color="orange"><b>Unloading...</b></span>')
        
        loading_dialog = self._create_loading_dialog("Unloading Multi-Sound...")
        
        def unload_in_thread():
            try:
                success = self.module_manager.cleanup_virtual_device()
                GLib.idle_add(lambda: self._on_unload_completed(success, loading_dialog))
            except Exception as e:
                GLib.idle_add(lambda: self._on_unload_error(str(e), loading_dialog))
        
        threading.Thread(target=unload_in_thread, daemon=True).start()
    
    def _on_load_completed(self, success, selected_devices, dialog):
        """Handle load completion"""
        dialog.destroy()
        
        # Restore button labels and update states
        self.load_button.set_label("Load Multi-Sound")
        self.unload_button.set_label("Unload Multi-Sound")
        
        if success:
            self.selected_devices = selected_devices
            self.is_loaded = True
            
            # Save selected devices to config
            device_ids = [d.id for d in selected_devices]
            self.config_manager.update_config(enabled_outputs=device_ids)
            
            # Update UI state (this will set button sensitivities correctly)
            self._update_ui_state()
            
            # Show success message
            device_names = ", ".join(d.name for d in selected_devices)
            self._show_info_dialog("Multi-Sound Loaded", 
                                 f"Successfully loaded Multi-Sound with outputs:\\n{device_names}")
        else:
            # Load failed - reset to unloaded state
            self.is_loaded = False
            self._update_ui_state()
            self._show_error_dialog("Load Failed", 
                                  "Failed to load Multi-Sound. Check the logs for details.")
    
    def _on_load_error(self, error_msg, dialog):
        """Handle load error"""
        dialog.destroy()
        
        # Restore button states
        self.load_button.set_label("Load Multi-Sound")
        self.unload_button.set_label("Unload Multi-Sound")
        self.is_loaded = False
        self._update_ui_state()
        
        self._show_error_dialog("Load Error", f"Error loading Multi-Sound:\\n{error_msg}")
    
    def _on_unload_completed(self, success, dialog):
        """Handle unload completion"""
        dialog.destroy()
        
        # Restore button labels
        self.load_button.set_label("Load Multi-Sound")
        self.unload_button.set_label("Unload Multi-Sound")
        
        if success:
            self.selected_devices = []
            self.is_loaded = False
            # Update UI state (this will set button sensitivities correctly)
            self._update_ui_state()
            self._show_info_dialog("Multi-Sound Unloaded", "Multi-Sound has been unloaded successfully.")
        else:
            # Unload failed - keep current state but restore buttons
            self._update_ui_state()
            self._show_error_dialog("Unload Failed", 
                                  "Failed to unload Multi-Sound. Check the logs for details.")
    
    def _on_unload_error(self, error_msg, dialog):
        """Handle unload error"""
        dialog.destroy()
        self._show_error_dialog("Unload Error", f"Error unloading Multi-Sound:\\n{error_msg}")
    
    def _on_volume_changed(self, scale):
        """Handle volume scale change from GUI"""
        value = scale.get_value()
        self.volume_value_label.set_text(f"{value:.1f}")
        self.config_manager.update_config(volume=value)
        
        # Apply volume change immediately if loaded
        if self.is_loaded:
            success = self.module_manager.set_virtual_device_volume(value)
            if not success:
                logger.warning("Failed to update volume in real-time")
    
    def _on_volume_changed_externally(self, new_volume: float):
        """Handle volume changes from system (external to GUI)"""
        def update_gui():
            # Update the GUI volume control to match system volume
            self.volume_scale.set_value(new_volume)
            self.volume_value_label.set_text(f"{new_volume:.1f}")
            
            # Update config
            self.config_manager.update_config(volume=new_volume)
            
            # Show brief status update
            self._show_volume_change_notification(new_volume)
        
        # Schedule GUI update on main thread
        GLib.idle_add(update_gui)
    
    def _show_volume_change_notification(self, volume: float):
        """Show brief notification of volume change"""
        # Update status temporarily
        old_text = self.status_label.get_text()
        volume_percent = int(volume * 100)
        
        if volume < 0.05:  # Very low volume warning
            self.status_label.set_markup(f'<span color="orange"><b>Volume Low: {volume_percent}%</b></span>')
        elif volume == 0.0:  # Muted warning
            self.status_label.set_markup(f'<span color="red"><b>Volume Muted!</b></span>')
        else:
            self.status_label.set_markup(f'<span color="blue"><b>Volume: {volume_percent}%</b></span>')
        
        # Restore original status after 2 seconds
        def restore_status():
            self._update_ui_state()
            return False
        
        GLib.timeout_add(2000, restore_status)
    
    def _on_show_monitors_toggled(self, checkbox):
        """Handle show monitors toggle"""
        active = checkbox.get_active()
        self.config_manager.update_config(show_monitors=active)
        self._refresh_devices()
    
    def _on_show_virtual_toggled(self, checkbox):
        """Handle show virtual devices toggle"""
        active = checkbox.get_active()
        self.config_manager.update_config(show_virtual=active)
        self._refresh_devices()
    
    def _on_device_toggled(self, checkbox, device):
        """Handle device checkbox toggle"""
        self._update_ui_state()
    
    def _on_refresh_devices(self, button):
        """Handle refresh devices button click"""
        self._refresh_devices()
    
    def _on_window_delete(self, widget, event):
        """Handle window delete event"""
        # Save window size
        width, height = self.get_size()
        self.config_manager.update_config(window_width=width, window_height=height)
        
        # Stop status updates
        if self.status_timeout_id:
            GLib.source_remove(self.status_timeout_id)
        
        # Cleanup if loaded
        if self.is_loaded:
            response = self._show_question_dialog(
                "Multi-Sound Active",
                "Multi-Sound is currently active. Unload before closing?"
            )
            if response == Gtk.ResponseType.YES:
                # Unload synchronously (this will stop volume monitoring)
                try:
                    self.module_manager.cleanup_virtual_device()
                except Exception as e:
                    logger.error(f"Error unloading on exit: {e}")
        else:
            # Stop volume monitoring even if not loaded
            try:
                self.module_manager.stop_volume_monitoring()
            except Exception as e:
                logger.error(f"Error stopping volume monitoring: {e}")
        
        return False  # Allow window to close
    
    # Dialog helpers
    def _create_loading_dialog(self, message):
        """Create a loading dialog"""
        dialog = Gtk.Dialog(title="Please Wait", parent=self)
        dialog.set_modal(True)
        dialog.set_resizable(False)
        
        content_area = dialog.get_content_area()
        
        hbox = Gtk.HBox(spacing=10)
        hbox.set_border_width(20)
        content_area.add(hbox)
        
        spinner = Gtk.Spinner()
        spinner.start()
        hbox.pack_start(spinner, False, False, 0)
        
        label = Gtk.Label(message)
        hbox.pack_start(label, False, False, 0)
        
        dialog.show_all()
        
        # Process pending events to show the dialog
        while Gtk.events_pending():
            Gtk.main_iteration()
        
        return dialog
    
    def _show_error_dialog(self, title, message):
        """Show error dialog"""
        dialog = Gtk.MessageDialog(
            parent=self,
            flags=Gtk.DialogFlags.MODAL,
            type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            message_format=title
        )
        dialog.format_secondary_text(message)
        dialog.run()
        dialog.destroy()
    
    def _show_info_dialog(self, title, message):
        """Show info dialog"""
        dialog = Gtk.MessageDialog(
            parent=self,
            flags=Gtk.DialogFlags.MODAL,
            type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            message_format=title
        )
        dialog.format_secondary_text(message)
        dialog.run()
        dialog.destroy()
    
    def _show_question_dialog(self, title, message):
        """Show question dialog"""
        dialog = Gtk.MessageDialog(
            parent=self,
            flags=Gtk.DialogFlags.MODAL,
            type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            message_format=title
        )
        dialog.format_secondary_text(message)
        response = dialog.run()
        dialog.destroy()
        return response

def main():
    """Main application entry point"""
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Create and run application
    app = MultiSoundWindow()
    
    try:
        Gtk.main()
    except KeyboardInterrupt:
        logger.info("Application interrupted by user")
    except Exception as e:
        logger.error(f"Application error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()