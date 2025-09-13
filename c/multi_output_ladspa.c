/*
 * Multi-Output LADSPA Plugin
 * 
 * A LADSPA plugin that takes a single stereo input and splits it to multiple
 * stereo outputs, similar to NoiseTorch but for output routing.
 * 
 * Author: Multi-Sound Project
 * License: GPL3+
 * 
 * Based on the NoiseTorch LADSPA implementation and LADSPA SDK examples.
 */

#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <ladspa.h>

/* Plugin configuration */
#define PLUGIN_UNIQUE_ID         16682995  /* Different from NoiseTorch */
#define PLUGIN_LABEL            "multi-output"
#define PLUGIN_NAME             "Multi-Output Audio Splitter"
#define PLUGIN_MAKER            "multi-sound"
#define PLUGIN_COPYRIGHT        "GPL3+"

/* Port configuration */
#define MAX_OUTPUT_PAIRS        4   /* 4 stereo pairs = 8 mono outputs */
#define INPUT_PORTS             2   /* Stereo input (L+R) */
#define OUTPUT_PORTS            (MAX_OUTPUT_PAIRS * 2)  /* 8 mono outputs */
#define CONTROL_PORTS           2   /* Volume and enable/disable */
#define TOTAL_PORTS             (INPUT_PORTS + OUTPUT_PORTS + CONTROL_PORTS)

/* Port indices */
#define PORT_INPUT_L            0
#define PORT_INPUT_R            1
#define PORT_OUTPUT_1L          2
#define PORT_OUTPUT_1R          3
#define PORT_OUTPUT_2L          4
#define PORT_OUTPUT_2R          5
#define PORT_OUTPUT_3L          6
#define PORT_OUTPUT_3R          7
#define PORT_OUTPUT_4L          8
#define PORT_OUTPUT_4R          9
#define PORT_VOLUME             10
#define PORT_ENABLE_MASK        11

/* Ring buffer implementation for audio buffering */
typedef struct {
    float *buffer;
    unsigned long size;
    unsigned long read_pos;
    unsigned long write_pos;
    unsigned long used;
} ring_buffer_t;

/* Plugin instance data */
typedef struct {
    /* Audio ports */
    LADSPA_Data *input_l;
    LADSPA_Data *input_r;
    LADSPA_Data *outputs[OUTPUT_PORTS];
    
    /* Control ports */
    LADSPA_Data *volume;
    LADSPA_Data *enable_mask;
    
    /* Internal state */
    ring_buffer_t ring_buffers[OUTPUT_PORTS];
    float sample_rate;
    int initialized;
} multi_output_instance_t;

/* Ring buffer functions */
static ring_buffer_t create_ring_buffer( unsigned long size ) {
    ring_buffer_t rb;
    rb.size = size;
    rb.buffer = (float*)calloc( size, sizeof( float ) );
    rb.read_pos = 0;
    rb.write_pos = 0;
    rb.used = 0;
    return rb;
}

static void destroy_ring_buffer( ring_buffer_t *rb ) {
    if ( rb->buffer ) {
        free( rb->buffer );
        rb->buffer = NULL;
    }
}

static void ring_buffer_write( ring_buffer_t *rb, float sample ) {
    rb->buffer[rb->write_pos] = sample;
    rb->write_pos = ( rb->write_pos + 1 ) % rb->size;
    if ( rb->used < rb->size ) {
        rb->used++;
    } else {
        rb->read_pos = ( rb->read_pos + 1 ) % rb->size;
    }
}

static float ring_buffer_read( ring_buffer_t *rb ) {
    if ( rb->used == 0 ) return 0.0f;
    
    float sample = rb->buffer[rb->read_pos];
    rb->read_pos = ( rb->read_pos + 1 ) % rb->size;
    rb->used--;
    return sample;
}

/* LADSPA plugin functions */
static LADSPA_Handle instantiate_plugin( const LADSPA_Descriptor *descriptor,
                                        unsigned long sample_rate ) {
    multi_output_instance_t *instance;
    int i;
    
    instance = (multi_output_instance_t*)malloc( sizeof( multi_output_instance_t ) );
    if ( !instance ) return NULL;
    
    /* Initialize instance */
    memset( instance, 0, sizeof( multi_output_instance_t ) );
    instance->sample_rate = (float)sample_rate;
    instance->initialized = 0;
    
    /* Create ring buffers for each output (buffer size = 0.1 seconds) */
    unsigned long buffer_size = (unsigned long)( sample_rate * 0.1f );
    for ( i = 0; i < OUTPUT_PORTS; i++ ) {
        instance->ring_buffers[i] = create_ring_buffer( buffer_size );
        if ( !instance->ring_buffers[i].buffer ) {
            /* Cleanup on failure */
            for ( int j = 0; j < i; j++ ) {
                destroy_ring_buffer( &instance->ring_buffers[j] );
            }
            free( instance );
            return NULL;
        }
    }
    
    return (LADSPA_Handle)instance;
}

static void connect_port( LADSPA_Handle instance, unsigned long port,
                         LADSPA_Data *data_location ) {
    multi_output_instance_t *plugin = (multi_output_instance_t*)instance;
    
    switch ( port ) {
        case PORT_INPUT_L:
            plugin->input_l = data_location;
            break;
        case PORT_INPUT_R:
            plugin->input_r = data_location;
            break;
        case PORT_VOLUME:
            plugin->volume = data_location;
            break;
        case PORT_ENABLE_MASK:
            plugin->enable_mask = data_location;
            break;
        default:
            if ( port >= PORT_OUTPUT_1L && port <= PORT_OUTPUT_4R ) {
                plugin->outputs[port - PORT_OUTPUT_1L] = data_location;
            }
            break;
    }
}

static void activate_plugin( LADSPA_Handle instance ) {
    multi_output_instance_t *plugin = (multi_output_instance_t*)instance;
    int i;
    
    /* Clear ring buffers */
    for ( i = 0; i < OUTPUT_PORTS; i++ ) {
        plugin->ring_buffers[i].read_pos = 0;
        plugin->ring_buffers[i].write_pos = 0;
        plugin->ring_buffers[i].used = 0;
        if ( plugin->ring_buffers[i].buffer ) {
            memset( plugin->ring_buffers[i].buffer, 0, 
                   plugin->ring_buffers[i].size * sizeof( float ) );
        }
    }
    
    plugin->initialized = 1;
}

static void run_plugin( LADSPA_Handle instance, unsigned long sample_count ) {
    multi_output_instance_t *plugin = (multi_output_instance_t*)instance;
    unsigned long i, j;
    float vol, mask;
    float input_l_sample, input_r_sample;
    
    if ( !plugin->initialized || !plugin->input_l || !plugin->input_r ) {
        return;
    }
    
    /* Get control values */
    vol = plugin->volume ? *(plugin->volume) : 1.0f;
    mask = plugin->enable_mask ? *(plugin->enable_mask) : 15.0f;  /* Default: all 4 pairs enabled */
    
    /* Clamp volume to reasonable range */
    if ( vol < 0.0f ) vol = 0.0f;
    if ( vol > 2.0f ) vol = 2.0f;
    
    /* Process each sample */
    for ( i = 0; i < sample_count; i++ ) {
        input_l_sample = plugin->input_l[i] * vol;
        input_r_sample = plugin->input_r[i] * vol;
        
        /* Write input to all enabled output ring buffers */
        for ( j = 0; j < MAX_OUTPUT_PAIRS; j++ ) {
            int pair_enabled = ( (int)mask & ( 1 << j ) ) != 0;
            
            if ( pair_enabled ) {
                /* Left channel of pair j */
                ring_buffer_write( &plugin->ring_buffers[j * 2], input_l_sample );
                /* Right channel of pair j */
                ring_buffer_write( &plugin->ring_buffers[j * 2 + 1], input_r_sample );
            } else {
                /* Write silence to disabled outputs */
                ring_buffer_write( &plugin->ring_buffers[j * 2], 0.0f );
                ring_buffer_write( &plugin->ring_buffers[j * 2 + 1], 0.0f );
            }
        }
    }
    
    /* Read from ring buffers to outputs */
    for ( j = 0; j < OUTPUT_PORTS; j++ ) {
        if ( plugin->outputs[j] ) {
            for ( i = 0; i < sample_count; i++ ) {
                plugin->outputs[j][i] = ring_buffer_read( &plugin->ring_buffers[j] );
            }
        }
    }
}

static void deactivate_plugin( LADSPA_Handle instance ) {
    /* Nothing special needed for deactivation */
    (void)instance;
}

static void cleanup_plugin( LADSPA_Handle instance ) {
    multi_output_instance_t *plugin = (multi_output_instance_t*)instance;
    int i;
    
    if ( plugin ) {
        /* Destroy ring buffers */
        for ( i = 0; i < OUTPUT_PORTS; i++ ) {
            destroy_ring_buffer( &plugin->ring_buffers[i] );
        }
        free( plugin );
    }
}

/* LADSPA descriptor */
static LADSPA_Descriptor *g_descriptor = NULL;

/* Initialize plugin descriptor */
static void init_descriptor( void ) {
    char **port_names;
    LADSPA_PortDescriptor *port_descriptors;
    LADSPA_PortRangeHint *port_range_hints;
    int i;
    
    g_descriptor = (LADSPA_Descriptor*)malloc( sizeof( LADSPA_Descriptor ) );
    if ( !g_descriptor ) return;
    
    /* Basic plugin info */
    g_descriptor->UniqueID = PLUGIN_UNIQUE_ID;
    g_descriptor->Label = strdup( PLUGIN_LABEL );
    g_descriptor->Properties = LADSPA_PROPERTY_HARD_RT_CAPABLE;
    g_descriptor->Name = strdup( PLUGIN_NAME );
    g_descriptor->Maker = strdup( PLUGIN_MAKER );
    g_descriptor->Copyright = strdup( PLUGIN_COPYRIGHT );
    g_descriptor->PortCount = TOTAL_PORTS;
    
    /* Allocate port arrays */
    port_descriptors = (LADSPA_PortDescriptor*)calloc( TOTAL_PORTS, sizeof( LADSPA_PortDescriptor ) );
    port_names = (char**)calloc( TOTAL_PORTS, sizeof( char* ) );
    port_range_hints = (LADSPA_PortRangeHint*)calloc( TOTAL_PORTS, sizeof( LADSPA_PortRangeHint ) );
    
    /* Input ports */
    port_descriptors[PORT_INPUT_L] = LADSPA_PORT_INPUT | LADSPA_PORT_AUDIO;
    port_names[PORT_INPUT_L] = strdup( "Input L" );
    port_range_hints[PORT_INPUT_L].HintDescriptor = 0;
    
    port_descriptors[PORT_INPUT_R] = LADSPA_PORT_INPUT | LADSPA_PORT_AUDIO;
    port_names[PORT_INPUT_R] = strdup( "Input R" );
    port_range_hints[PORT_INPUT_R].HintDescriptor = 0;
    
    /* Output ports */
    const char *output_names[] = {
        "Output 1L", "Output 1R", "Output 2L", "Output 2R",
        "Output 3L", "Output 3R", "Output 4L", "Output 4R"
    };
    
    for ( i = 0; i < OUTPUT_PORTS; i++ ) {
        port_descriptors[PORT_OUTPUT_1L + i] = LADSPA_PORT_OUTPUT | LADSPA_PORT_AUDIO;
        port_names[PORT_OUTPUT_1L + i] = strdup( output_names[i] );
        port_range_hints[PORT_OUTPUT_1L + i].HintDescriptor = 0;
    }
    
    /* Control ports */
    port_descriptors[PORT_VOLUME] = LADSPA_PORT_INPUT | LADSPA_PORT_CONTROL;
    port_names[PORT_VOLUME] = strdup( "Volume" );
    port_range_hints[PORT_VOLUME].HintDescriptor = 
        LADSPA_HINT_BOUNDED_BELOW | LADSPA_HINT_BOUNDED_ABOVE | LADSPA_HINT_DEFAULT_1;
    port_range_hints[PORT_VOLUME].LowerBound = 0.0f;
    port_range_hints[PORT_VOLUME].UpperBound = 2.0f;
    
    port_descriptors[PORT_ENABLE_MASK] = LADSPA_PORT_INPUT | LADSPA_PORT_CONTROL;
    port_names[PORT_ENABLE_MASK] = strdup( "Enable Mask" );
    port_range_hints[PORT_ENABLE_MASK].HintDescriptor = 
        LADSPA_HINT_BOUNDED_BELOW | LADSPA_HINT_BOUNDED_ABOVE | LADSPA_HINT_DEFAULT_MAXIMUM | LADSPA_HINT_INTEGER;
    port_range_hints[PORT_ENABLE_MASK].LowerBound = 0.0f;
    port_range_hints[PORT_ENABLE_MASK].UpperBound = 15.0f;  /* 2^4 - 1 for 4 pairs */
    
    /* Assign arrays to descriptor */
    g_descriptor->PortDescriptors = (const LADSPA_PortDescriptor*)port_descriptors;
    g_descriptor->PortNames = (const char**)port_names;
    g_descriptor->PortRangeHints = (const LADSPA_PortRangeHint*)port_range_hints;
    
    /* Assign function pointers */
    g_descriptor->instantiate = instantiate_plugin;
    g_descriptor->connect_port = connect_port;
    g_descriptor->activate = activate_plugin;
    g_descriptor->run = run_plugin;
    g_descriptor->run_adding = NULL;
    g_descriptor->set_run_adding_gain = NULL;
    g_descriptor->deactivate = deactivate_plugin;
    g_descriptor->cleanup = cleanup_plugin;
}

/* Cleanup descriptor */
static void cleanup_descriptor( void ) {
    int i;
    
    if ( g_descriptor ) {
        free( (char*)g_descriptor->Label );
        free( (char*)g_descriptor->Name );
        free( (char*)g_descriptor->Maker );
        free( (char*)g_descriptor->Copyright );
        
        if ( g_descriptor->PortNames ) {
            for ( i = 0; i < g_descriptor->PortCount; i++ ) {
                free( (char*)g_descriptor->PortNames[i] );
            }
            free( (char**)g_descriptor->PortNames );
        }
        
        free( (LADSPA_PortDescriptor*)g_descriptor->PortDescriptors );
        free( (LADSPA_PortRangeHint*)g_descriptor->PortRangeHints );
        free( g_descriptor );
        g_descriptor = NULL;
    }
}

/* Plugin entry point */
const LADSPA_Descriptor *ladspa_descriptor( unsigned long index ) {
    if ( index == 0 ) {
        if ( !g_descriptor ) {
            init_descriptor( );
        }
        return g_descriptor;
    }
    return NULL;
}

/* Library initialization/cleanup - using constructor/destructor attributes */
__attribute__((constructor))
void plugin_init( void ) {
    /* Called when library is loaded */
}

__attribute__((destructor)) 
void plugin_fini( void ) {
    /* Called when library is unloaded */
    cleanup_descriptor( );
}
