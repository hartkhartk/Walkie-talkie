/**
 * @file main.c
 * @brief נקודת כניסה ראשית למכשיר הקשר
 * 
 * Advanced Walkie-Talkie Firmware
 * מכשיר קשר מתקדם
 */

#include <stdio.h>
#include <string.h>

#include "config.h"
#include "hal/buttons.h"
#include "hal/display.h"
#include "core/device_state.h"
#include "core/dial_manager.h"
#include "comm/protocol.h"

// =============================================================================
// Platform-Specific Includes
// =============================================================================

#ifdef ESP32
    #include "freertos/FreeRTOS.h"
    #include "freertos/task.h"
    #include "esp_log.h"
    #include "nvs_flash.h"
    
    static const char* TAG = "WT-MAIN";
    #define LOG_INFO(fmt, ...) ESP_LOGI(TAG, fmt, ##__VA_ARGS__)
    #define LOG_ERROR(fmt, ...) ESP_LOGE(TAG, fmt, ##__VA_ARGS__)
    #define DELAY_MS(ms) vTaskDelay(pdMS_TO_TICKS(ms))
#else
    // Simulator / PC build
    #include <unistd.h>
    #define LOG_INFO(fmt, ...) printf("[INFO] " fmt "\n", ##__VA_ARGS__)
    #define LOG_ERROR(fmt, ...) printf("[ERROR] " fmt "\n", ##__VA_ARGS__)
    #define DELAY_MS(ms) usleep((ms) * 1000)
#endif

// =============================================================================
// Global State
// =============================================================================

static device_context_t g_device_ctx;
static dial_manager_t g_dial_manager;
static bool g_running = true;

// =============================================================================
// Button Callback
// =============================================================================

static void on_button_event(button_id_t button, button_event_t event) {
    // Pass event to device state machine
    device_handle_button(&g_device_ctx, button, event);
}

// =============================================================================
// Talk Mode Callback
// =============================================================================

static void on_talk_mode_change(void) {
    talk_mode_t mode = buttons_get_talk_mode();
    LOG_INFO("Talk mode changed: %d", mode);
    
    // Update any audio state based on talk mode
    // TODO: Implement audio control
}

// =============================================================================
// Visibility Callback
// =============================================================================

static void on_visibility_change(void) {
    visibility_mode_t vis = buttons_get_visibility_mode();
    g_device_ctx.is_visible = (vis == VISIBILITY_VISIBLE);
    LOG_INFO("Visibility changed: %s", g_device_ctx.is_visible ? "visible" : "hidden");
}

// =============================================================================
// Volume Callback
// =============================================================================

static void on_volume_change(int8_t delta) {
    rotary_state_t vol = buttons_get_volume();
    LOG_INFO("Volume: %d", vol.absolute);
    
    // TODO: Update audio volume
}

// =============================================================================
// Protocol Message Callback
// =============================================================================

static void on_protocol_message(message_type_t type, const char* src_id,
                                const void* payload, uint16_t len) {
    switch (type) {
        case MSG_DISCOVER_RESPONSE:
            // Add to scan results
            LOG_INFO("Discovered device: %s", src_id);
            break;
            
        case MSG_CALL_REQUEST:
            // Incoming call
            LOG_INFO("Incoming call from: %s", src_id);
            strncpy(g_device_ctx.current_connection.device.id, src_id, DEVICE_ID_LENGTH);
            g_device_ctx.connected_to_frequency = false;
            strcpy(g_device_ctx.message_text, src_id);
            device_set_state(&g_device_ctx, STATE_INCOMING_REQUEST);
            break;
            
        case MSG_CALL_ACCEPT:
            // Call accepted
            LOG_INFO("Call accepted by: %s", src_id);
            g_device_ctx.is_connected = true;
            device_set_state(&g_device_ctx, STATE_IN_CALL);
            break;
            
        case MSG_CALL_REJECT:
            LOG_INFO("Call rejected by: %s", src_id);
            strcpy(g_device_ctx.message_title, "Rejected");
            strcpy(g_device_ctx.message_text, "Call declined");
            g_device_ctx.message_timeout = 2000;
            device_set_state(&g_device_ctx, STATE_MESSAGE);
            break;
            
        case MSG_FREQ_JOIN_ACCEPT:
            LOG_INFO("Joined frequency");
            g_device_ctx.is_connected = true;
            g_device_ctx.connected_to_frequency = true;
            device_set_state(&g_device_ctx, STATE_IN_FREQUENCY);
            break;
            
        case MSG_FREQ_INVITE:
            {
                const freq_invite_t* invite = (const freq_invite_t*)payload;
                LOG_INFO("Frequency invite from: %s", invite->inviter_id);
                strncpy(g_device_ctx.current_connection.frequency.id, 
                       invite->freq_id, FREQUENCY_ID_LENGTH);
                g_device_ctx.connected_to_frequency = true;
                snprintf(g_device_ctx.message_text, sizeof(g_device_ctx.message_text),
                        "Invite: %s", invite->inviter_name);
                device_set_state(&g_device_ctx, STATE_INCOMING_REQUEST);
            }
            break;
            
        case MSG_VOICE_DATA:
            // Handle incoming audio
            // TODO: Play audio
            break;
            
        case MSG_CALL_END:
        case MSG_FREQ_CLOSE:
        case MSG_FREQ_KICK:
            LOG_INFO("Disconnected");
            g_device_ctx.is_connected = false;
            device_set_state(&g_device_ctx, STATE_IDLE);
            break;
            
        default:
            break;
    }
}

// =============================================================================
// Initialization
// =============================================================================

static void init_system(void) {
    LOG_INFO("Initializing Walkie-Talkie v%s", FIRMWARE_VERSION);
    
#ifdef ESP32
    // Initialize NVS
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);
#endif
    
    // Initialize HAL
    buttons_init();
    display_init();
    
    // Set callbacks
    buttons_set_callback(on_button_event);
    buttons_set_talk_mode_callback(on_talk_mode_change);
    buttons_set_visibility_callback(on_visibility_change);
    buttons_set_volume_callback(on_volume_change);
    
    // Initialize protocol
    protocol_init();
    protocol_set_callback(on_protocol_message);
    
    // Initialize device state
    device_init(&g_device_ctx);
    
    // Initialize dial manager (15 positions with thread management)
    dial_manager_init(&g_dial_manager);
    LOG_INFO("Dial manager ready: max %d concurrent connections", MAX_DIAL_THREADS);
    
    LOG_INFO("Device ID: %s", g_device_ctx.device_id);
    LOG_INFO("Initialization complete");
}

// =============================================================================
// Main Loop
// =============================================================================

static void main_loop(void) {
    while (g_running) {
        // Update buttons (poll hardware)
        buttons_update();
        
        // Update device state machine
        device_update(&g_device_ctx);
        
        // Handle recording
        if (g_device_ctx.is_recording) {
            // TODO: Record audio to buffer
        }
        
        // Handle audio transmission based on integrated PTT button state
        // (buttons_is_transmitting checks both the slide switch and button press)
        if (g_device_ctx.is_connected && !g_device_ctx.is_muted) {
            if (buttons_is_transmitting()) {
                // TODO: Capture and send audio
            }
        }
        
        // Small delay to prevent CPU hogging
        DELAY_MS(10);
    }
}

// =============================================================================
// Entry Point
// =============================================================================

#ifdef ESP32
void app_main(void) {
    init_system();
    main_loop();
}
#else
int main(int argc, char* argv[]) {
    (void)argc;
    (void)argv;
    
    printf("=================================================\n");
    printf("  Advanced Walkie-Talkie - Console Mode\n");
    printf("  מכשיר קשר מתקדם\n");
    printf("=================================================\n\n");
    printf("Note: For full simulation with GUI, run:\n");
    printf("  cd simulator && python main.py\n\n");
    
    init_system();
    
    // In console mode, just show device ID and exit
    printf("Device initialized with ID: %s\n", g_device_ctx.device_id);
    printf("Current state: %s\n", device_state_name(g_device_ctx.current_state));
    
    return 0;
}
#endif

