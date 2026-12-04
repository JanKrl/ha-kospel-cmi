export const TRANSLATIONS = {
  en: {
    card_title_program: "Kospel Program Editor",
    card_title_weekday: "Kospel Weekday Schedule",
    schedule_type: "Schedule Type",
    program_number: "Program Number",
    ch: "Central Heating (CH)",
    dhw: "Hot Water (DHW)",
    circulation: "Circulation",
    program_n: "Program {n}",
    no_program: "No program",
    no_program_timeline: "Program is empty",
    time_slots: "Time Slots ({current}/{max})",
    add_slot: "+ Add Slot",
    remove: "Remove",
    to: "to",
    cancel: "Cancel",
    save_program: "Save Program",
    program_saved: "Saved",
    save_schedule: "Save Schedule",
    schedule_saved: "Saved",
    unsaved_title: "Unsaved Changes",
    unsaved_body_program:
      "You have unsaved changes in Program {program} ({type}). What would you like to do before switching?",
    unsaved_body_weekday:
      "You have unsaved changes in your {type} weekday schedule. What would you like to do before switching?",
    save_and_switch: "Save & Switch",
    abandon_and_switch: "Abandon Changes & Switch",
    drag_start_time: "Drag start time ({time})",
    drag_boundary: "Drag boundary ({time})",
    drag_end_time: "Drag end time ({time})",
    preset_off: "Off",
    preset_eco: "Eco",
    preset_comfort: "Comfort",
    preset_comfort_plus: "Comfort+",
    preset_comfort_minus: "Comfort-",
    preset_antifreeze: "Antifreeze",
    preset_economy: "Economy",
    preset_on: "On",
    monday: "Monday",
    tuesday: "Tuesday",
    wednesday: "Wednesday",
    thursday: "Thursday",
    friday: "Friday",
    saturday: "Saturday",
    sunday: "Sunday",
    max_slots_error: "Maximum 5 time slots allowed per program.",
    slot_stop_before_start_error:
      "Slot {slot}: Stop time ({stop}) must be strictly after start time ({start}).",
    slot_gap_error:
      "Slot {nextSlot} must start at least 1 minute after Slot {slot} ends ({stop}).",
    failed_load_program: "Failed to load program: {error}",
    failed_save_program: "Failed to save program: {error}",
    failed_load_schedule: "Failed to load weekday schedule: {error}",
    failed_save_schedule: "Failed to save weekday schedule: {error}",
    empty_program_title: "Program {n} is empty",
    empty_program_info:
      "Click '+ Add Slot' or empty space on timeline to start.",
    empty_program_timeline: "No active time slots — Click to add",
    add_slot_here: "Add slot",
    click_to_add_slot: "Click empty space to add a time slot here",
  },
  pl: {
    card_title_program: "Edytor programów Kospel",
    card_title_weekday: "Harmonogram tygodniowy Kospel",
    schedule_type: "Typ harmonogramu",
    program_number: "Numer programu",
    ch: "Centralne Ogrzewanie (CO)",
    dhw: "Ciepła Woda Użytkowa (CWU)",
    circulation: "Cyrkulacja",
    program_n: "Program {n}",
    no_program: "Brak programu",
    no_program_timeline: "Program jest pusty",
    time_slots: "Przedziały czasowe ({current}/{max})",
    add_slot: "+ Dodaj przedział",
    remove: "Usuń",
    to: "do",
    cancel: "Anuluj",
    save_program: "Zapisz program",
    program_saved: "Zapisano",
    save_schedule: "Zapisz harmonogram",
    schedule_saved: "Zapisano",
    unsaved_title: "Niezapisane zmiany",
    unsaved_body_program:
      "Masz niezapisane zmiany w Programie {program} ({type}). Co chcesz zrobić przed przełączeniem?",
    unsaved_body_weekday:
      "Masz niezapisane zmiany w harmonogramie tygodniowym ({type}). Co chcesz zrobić przed przełączeniem?",
    save_and_switch: "Zapisz i przełącz",
    abandon_and_switch: "Odrzuć zmiany i przełącz",
    drag_start_time: "Przeciągnij czas rozpoczęcia ({time})",
    drag_boundary: "Przeciągnij granicę ({time})",
    drag_end_time: "Przeciągnij czas zakończenia ({time})",
    preset_off: "Wyłączone",
    preset_eco: "Eko",
    preset_comfort: "Komfort",
    preset_comfort_plus: "Komfort+",
    preset_comfort_minus: "Komfort-",
    preset_antifreeze: "Ochrona przed zamarzaniem",
    preset_economy: "Ekonomiczny",
    preset_on: "Włączone",
    monday: "Poniedziałek",
    tuesday: "Wtorek",
    wednesday: "Środa",
    thursday: "Czwartek",
    friday: "Piątek",
    saturday: "Sobota",
    sunday: "Niedziela",
    max_slots_error: "Maksymalnie 5 przedziałów czasowych na program.",
    slot_stop_before_start_error:
      "Przedział {slot}: Czas zakończenia ({stop}) musi być późniejszy niż czas rozpoczęcia ({start}).",
    slot_gap_error:
      "Przedział {nextSlot} musi rozpoczynać się co najmniej 1 minutę po zakończeniu Przedziału {slot} ({stop}).",
    failed_load_program: "Nie udało się pobrać programu: {error}",
    failed_save_program: "Nie udało się zapisać programu: {error}",
    failed_load_schedule:
      "Nie udało się pobrać harmonogramu tygodniowego: {error}",
    failed_save_schedule:
      "Nie udało się zapisać harmonogramu tygodniowego: {error}",
    empty_program_title: "Program {n} jest pusty",
    empty_program_info:
      "Kliknij „+ Dodaj przedział” lub wolne miejsce na osi czasu, aby rozpocząć.",
    empty_program_timeline: "Brak aktywnych przedziałów — Kliknij, aby dodać",
    add_slot_here: "Dodaj przedział",
    click_to_add_slot: "Kliknij w wolne miejsce, aby dodać przedział",
  },
};

export function localize(key, lang = "en", placeholders = {}) {
  const langKey = (lang || "en").toLowerCase().split("-")[0];
  const dict = TRANSLATIONS[langKey] || TRANSLATIONS.en;
  let text = dict[key] || TRANSLATIONS.en[key] || key;
  const entries = Object.entries(placeholders || {});
  for (let i = 0; i < entries.length; i++) {
    const [pKey, pVal] = entries[i];
    text = text.replace(new RegExp("\\{" + pKey + "\\}", "g"), String(pVal));
  }
  return text;
}

export function getCardLanguage(config, hass) {
  if (config && config.language) {
    return config.language;
  }
  if (hass) {
    return (
      hass.language ||
      (hass.locale && hass.locale.language) ||
      "en"
    );
  }
  return "en";
}

export function escapeHtml(value) {
  return String(value === null || value === undefined ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function minuteToTime(min) {
  if (min >= 1440) return "23:59";
  const clamped = Math.max(0, min);
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  return String(h).padStart(2, "0") + ":" + String(m).padStart(2, "0");
}

export function minuteToDisplayTime(min) {
  if (min >= 1440) return "24:00";
  const clamped = Math.max(0, min);
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  return String(h).padStart(2, "0") + ":" + String(m).padStart(2, "0");
}

export function timeToMinute(timeStr) {
  if (!timeStr) return 0;
  const parts = String(timeStr).split(":").map(Number);
  const h = parts[0] || 0;
  const m = parts[1] || 0;
  if (h === 23 && m === 59) return 1440;
  return h * 60 + m;
}

/**
 * Presets aligned 1:1 with kospel-cmi-lib ChPreset and DhwPreset enums:
 * - ChPreset: ANTIFREEZE=1, COMFORT=2, COMFORT_MINUS=3, COMFORT_PLUS=4
 * - DhwPreset: ECONOMY=1, COMFORT=2
 * - Circulation: OFF=0, ON=1
 */
export function getPresetsForScheduleType(scheduleType, t) {
  if (scheduleType === "dhw") {
    return [
      { id: 1, name: t("preset_economy"), color: "#10b981", icon: "mdi:leaf" },
      { id: 2, name: t("preset_comfort"), color: "#f97316", icon: "mdi:thermometer" },
    ];
  }
  if (scheduleType === "circulation") {
    return [
      { id: 0, name: t("preset_off"), color: "#6b7280", icon: "mdi:power" },
      { id: 1, name: t("preset_on"), color: "#3b82f6", icon: "mdi:sync" },
    ];
  }
  return [
    { id: 1, name: t("preset_antifreeze"), color: "#3b82f6", icon: "mdi:snowflake" },
    { id: 2, name: t("preset_comfort"), color: "#f97316", icon: "mdi:thermometer" },
    { id: 3, name: t("preset_comfort_minus"), color: "#facc15", icon: "mdi:thermometer-minus" },
    { id: 4, name: t("preset_comfort_plus"), color: "#ef4444", icon: "mdi:thermometer-plus" },
  ];
}

export function getPresetInfo(scheduleType, presetId, t) {
  const presets = getPresetsForScheduleType(scheduleType, t);
  return presets.find((p) => p.id === presetId) || presets[0];
}

export function resolveKospelDeviceId(config, hass) {
  if (config && config.device_id) {
    return config.device_id;
  }
  if (hass && hass.entities) {
    const entries = Object.values(hass.entities);
    const kospelClimate = entries.find(
      (entry) =>
        entry &&
        entry.platform === "kospel" &&
        typeof entry.entity_id === "string" &&
        entry.entity_id.indexOf("climate.") === 0
    );
    if (kospelClimate) {
      return kospelClimate.device_id || kospelClimate.entity_id;
    }
  }
  if (hass && hass.states) {
    const fallbackEntity = Object.values(hass.states).find(
      (stateObj) =>
        stateObj &&
        typeof stateObj.entity_id === "string" &&
        (stateObj.entity_id.indexOf("climate.kospel") === 0 ||
          stateObj.entity_id.indexOf("climate.heater") === 0 ||
          stateObj.entity_id.indexOf("climate.grzejnik") === 0)
    );
    if (fallbackEntity) {
      return fallbackEntity.entity_id;
    }
  }
  return "";
}

/**
 * Ensures custom elements are defined AFTER Home Assistant's app.js has installed
 * its Scoped CustomElementRegistryPolyfill (which replaces window.customElements
 * and window.HTMLElement during early boot in HA 2026.x).
 * When loaded via lovelace/resources, <home-assistant> is already defined so this
 * runs synchronously with zero delay.
 */
export function registerWhenHaReady(defineFn) {
  if (window.customElements && window.customElements.get("home-assistant")) {
    defineFn();
    return;
  }
  const start = Date.now();
  const timer = setInterval(() => {
    if (
      (window.customElements && window.customElements.get("home-assistant")) ||
      Date.now() - start > 5000
    ) {
      clearInterval(timer);
      defineFn();
    }
  }, 25);
}

export const SHARED_CARD_STYLES = `
  :host {
    display: block;
  }
  ha-card {
    padding: 16px;
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    border-radius: var(--ha-card-border-radius, 12px);
    box-shadow: var(--ha-card-box-shadow, none);
    box-sizing: border-box;
    overflow: hidden;
    position: relative;
    isolation: isolate;
    contain: content;
    container-type: inline-size;
  }
  .card-header-title {
    font-size: 18px;
    font-weight: 600;
    color: var(--primary-text-color, #212121);
    margin: 0 0 14px 0;
    line-height: 1.3;
  }
  select {
    padding: 8px 12px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, #e0e0e0);
    background: var(--secondary-background-color, #f9f9f9);
    color: var(--primary-text-color, #212121);
    font-size: 14px;
    width: 100%;
    min-width: 0;
    box-sizing: border-box;
    text-overflow: ellipsis;
  }
  button {
    border: none;
    border-radius: 8px;
    font-family: inherit;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    box-sizing: border-box;
  }
  button:disabled {
    opacity: 0.65;
    cursor: default;
  }
  .btn-row {
    display: flex;
    gap: 12px;
    margin-top: 16px;
    width: 100%;
  }
  .btn-row button {
    flex: 1;
    justify-content: center;
    height: 40px;
    padding: 0 16px;
    font-size: 14px;
    white-space: nowrap;
    min-width: 0;
  }
  .btn-primary {
    background: var(--primary-color, #3b82f6);
    color: #fff;
  }
  .btn-success {
    background: #10b981;
    color: #fff;
  }
  .btn-secondary {
    background: var(--secondary-background-color, #e5e7eb);
    color: var(--primary-text-color, #212121);
  }
  .btn-danger {
    background: #ef4444;
    color: #fff;
  }
  .alert-error {
    padding: 10px;
    background: #fee2e2;
    color: #991b1b;
    border-radius: 8px;
    font-size: 13px;
    margin-bottom: 12px;
  }
  .spinner {
    border: 2px solid rgba(255, 255, 255, 0.3);
    border-radius: 50%;
    border-top: 2px solid #fff;
    width: 14px;
    height: 14px;
    animation: kospelSpin 0.8s linear infinite;
  }
  .confirm-modal-overlay {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    background: rgba(15, 23, 42, 0.6);
    backdrop-filter: blur(4px);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 1000;
    animation: kospelFadeIn 0.15s ease-out;
  }
  .confirm-modal-dialog {
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #1e293b);
    border-radius: 16px;
    padding: 20px;
    width: 340px;
    max-width: 90vw;
    box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.2);
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
  .confirm-modal-title {
    font-size: 16px;
    font-weight: 700;
    margin: 0;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .confirm-modal-body {
    font-size: 14px;
    color: var(--secondary-text-color, #64748b);
    line-height: 1.5;
  }
  .confirm-modal-actions {
    display: flex;
    flex-direction: column;
    gap: 8px;
    width: 100%;
  }
  @keyframes kospelFadeIn {
    from { opacity: 0; transform: scale(0.96); }
    to { opacity: 1; transform: scale(1); }
  }
  @keyframes kospelSpin {
    0% { transform: rotate(0deg); }
    100% { transform: rotate(360deg); }
  }
`;
