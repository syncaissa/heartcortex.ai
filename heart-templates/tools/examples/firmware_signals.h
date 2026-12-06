/* Firmware variables the product already keeps. */
volatile float room_temp_c;       // heart: unit=Cel range=-40..85 title="Room temperature"
volatile uint16_t fan_rpm;        // heart: unit=rpm range=0..3000
volatile bool filter_dirty;
volatile float fan_speed_target;  // heart: unit=% range=0..100 writable
