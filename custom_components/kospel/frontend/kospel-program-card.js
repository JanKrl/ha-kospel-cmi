import {
  SHARED_CARD_STYLES,
  escapeHtml,
  getCardLanguage,
  getPresetInfo,
  getPresetsForScheduleType,
  localize,
  minuteToDisplayTime,
  minuteToTime,
  registerWhenHaReady,
  resolveKospelDeviceId,
  timeToMinute,
} from "./kospel-schedule-shared.js";

registerWhenHaReady(() => {
class KospelProgramCard extends window.HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._scheduleType = "ch";
    this._programId = 1;
    this._slidingPrecision = 5;
    this._slots = [
      { start_minute: 0, stop_minute: 359, preset_id: 1 },
      { start_minute: 360, stop_minute: 1319, preset_id: 2 },
      { start_minute: 1320, stop_minute: 1440, preset_id: 1 },
    ];
    this._loading = false;
    this._error = null;
    this._isSaved = false;
    this._errorTimer = null;
    this._activeDragCleanup = null;
    this._isDragging = false;
    this._activeSlotIndex = 0;
    this._hasUnsavedChanges = false;
    this._confirmModalOpen = false;
    this._pendingSwitch = null;
    this._initialized = false;
  }

  disconnectedCallback() {
    if (this._errorTimer) {
      clearTimeout(this._errorTimer);
      this._errorTimer = null;
    }
    if (this._activeDragCleanup) {
      this._activeDragCleanup();
      this._activeDragCleanup = null;
    }
  }

  _t(key, placeholders = {}) {
    return localize(key, getCardLanguage(this._config, this._hass), placeholders);
  }

  _setError(msg) {
    this._error = msg;
    if (this._errorTimer) clearTimeout(this._errorTimer);
    if (msg) {
      this._errorTimer = setTimeout(() => {
        this._error = null;
        this._render();
      }, 4000);
    }
  }

  _markUnsaved() {
    this._hasUnsavedChanges = true;
    this._isSaved = false;
    this._error = null;
  }

  set hass(hass) {
    const isFirstHass = !this._hass && hass;
    this._hass = hass;
    if (!this._initialized) {
      this._initialized = true;
      this._render();
      if (isFirstHass) {
        this._loadProgram();
      }
    }
  }

  async _performSwitch(newType, newProgramId) {
    this._confirmModalOpen = false;
    this._pendingSwitch = null;
    this._scheduleType = newType;
    this._programId = newProgramId;
    this._hasUnsavedChanges = false;
    this._isSaved = false;
    this._render();

    await this._loadProgram();
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return {
      columns: 12,
      min_columns: 6,
    };
  }

  setConfig(config) {
    this._config = {
      title: "",
      schedule_type: "ch",
      program_id: 1,
      sliding_precision: 5,
      ...(config || {}),
    };
    if (this._config.schedule_type) {
      this._scheduleType = this._config.schedule_type;
    }
    if (this._config.program_id) {
      const pId = parseInt(this._config.program_id, 10);
      if (!isNaN(pId)) {
        this._programId = pId;
      }
    }
    const prec = parseInt(this._config.sliding_precision, 10);
    this._slidingPrecision = isNaN(prec) ? 5 : Math.max(1, Math.min(60, prec));
    this._render();
  }

  static getStubConfig(hass) {
    return {
      title: "",
      device_id: resolveKospelDeviceId(null, hass),
      schedule_type: "ch",
      program_id: 1,
      sliding_precision: 5,
    };
  }

  static getConfigElement() {
    return document.createElement("kospel-program-card-editor");
  }

  _getPresets() {
    return getPresetsForScheduleType(this._scheduleType, (k, p) => this._t(k, p));
  }

  _getPresetInfo(presetId) {
    return getPresetInfo(this._scheduleType, presetId, (k, p) => this._t(k, p));
  }

  _getDeviceId() {
    return resolveKospelDeviceId(this._config, this._hass);
  }

  async _loadProgram() {
    if (!this._hass) return;
    const deviceId = this._getDeviceId();

    this._loading = true;
    this._error = null;
    this._render();

    try {
      const serviceData = {
        schedule_type: this._scheduleType,
        program_id: this._programId,
      };
      if (deviceId) {
        serviceData.device_id = deviceId;
      }

      const response = await this._hass.callWS({
        type: "call_service",
        domain: "kospel",
        service: "get_program",
        service_data: serviceData,
        return_response: true,
      });

      if (response && response.response && Array.isArray(response.response.slots)) {
        const validSlots = response.response.slots.filter(
          (s) =>
            s &&
            typeof s.start_minute === "number" &&
            typeof s.stop_minute === "number" &&
            s.start_minute >= 0 &&
            s.stop_minute > s.start_minute &&
            s.start_minute <= 1440
        );
        this._slots = validSlots;
        this._isSaved = true;
        this._hasUnsavedChanges = false;
      }
    } catch (err) {
      this._setError(
        this._t("failed_load_program", { error: (err && err.message) || err })
      );
    } finally {
      this._loading = false;
      this._render();
    }
  }

  async _saveProgram() {
    if (!this._hass) return false;
    const deviceId = this._getDeviceId();

    for (let i = 0; i < this._slots.length; i++) {
      const slot = this._slots[i];
      if (slot.stop_minute <= slot.start_minute) {
        this._setError(
          this._t("slot_stop_before_start_error", {
            slot: i + 1,
            stop: minuteToTime(slot.stop_minute),
            start: minuteToTime(slot.start_minute),
          })
        );
        this._render();
        return false;
      }
    }

    this._slots.sort((a, b) => a.start_minute - b.start_minute);

    for (let i = 0; i < this._slots.length - 1; i++) {
      const currentStop = this._slots[i].stop_minute;
      const nextStart = this._slots[i + 1].start_minute;
      if (nextStart <= currentStop) {
        this._setError(
          this._t("slot_gap_error", {
            slot: i + 1,
            nextSlot: i + 2,
            stop: minuteToTime(currentStop),
          })
        );
        this._render();
        return false;
      }
    }

    this._loading = true;
    this._error = null;
    this._render();

    try {
      const serviceData = {
        schedule_type: this._scheduleType,
        program_id: this._programId,
        slots: this._slots,
      };
      if (deviceId) {
        serviceData.device_id = deviceId;
      }

      await this._hass.callService("kospel", "set_program", serviceData);
      this._isSaved = true;
      this._hasUnsavedChanges = false;
      return true;
    } catch (err) {
      this._isSaved = false;
      this._setError(
        this._t("failed_save_program", { error: (err && err.message) || err })
      );
      return false;
    } finally {
      this._loading = false;
      this._render();
    }
  }

  _addSlotInGap(gapStart, gapStop, clickedMin) {
    if (this._slots.length >= 5) {
      this._setError(this._t("max_slots_error"));
      this._render();
      return;
    }

    const maxDuration = gapStop - gapStart;
    if (maxDuration < 1) {
      return;
    }

    const duration = Math.min(120, maxDuration);
    let newStart = gapStart;
    if (clickedMin !== undefined) {
      const halfDur = Math.floor(duration / 2);
      newStart = clickedMin - halfDur;
    }

    const maxStart = gapStop - duration;
    newStart = Math.max(gapStart, Math.min(maxStart, newStart));
    let newStop = newStart + duration;

    if (newStop > gapStop) {
      newStop = gapStop;
    }
    if (newStart < gapStart) {
      newStart = gapStart;
    }

    const defaultPresetId = this._getPresets()[0].id;
    this._markUnsaved();
    this._slots.push({
      start_minute: newStart,
      stop_minute: newStop,
      preset_id: defaultPresetId,
    });

    this._slots.sort((a, b) => a.start_minute - b.start_minute);
    this._activeSlotIndex = this._slots.findIndex(
      (s) => s.start_minute === newStart
    );
    this._render();
  }

  _addSlot() {
    if (this._slots.length >= 5) {
      this._setError(this._t("max_slots_error"));
      this._render();
      return;
    }

    this._slots.sort((a, b) => a.start_minute - b.start_minute);

    let bestGapStart = 0;
    let bestGapStop = 1439;
    let maxGapLength = 0;

    let prevStop = -1;
    for (let i = 0; i < this._slots.length; i++) {
      const gStart = prevStop < 0 ? 0 : prevStop + 1;
      const gStop = this._slots[i].start_minute - 1;
      const gapLength = gStop - gStart + 1;
      if (gapLength > maxGapLength) {
        maxGapLength = gapLength;
        bestGapStart = gStart;
        bestGapStop = gStop;
      }
      prevStop = this._slots[i].stop_minute;
    }

    const endGapStart = prevStop < 1440 ? prevStop + 1 : 1440;
    const endGapStop = 1439;
    const endGapLength = endGapStop - endGapStart + 1;
    if (endGapLength > maxGapLength) {
      maxGapLength = endGapLength;
      bestGapStart = endGapStart;
      bestGapStop = endGapStop;
    }

    if (maxGapLength < 1) {
      this._setError(this._t("max_slots_error"));
      this._render();
      return;
    }

    this._addSlotInGap(bestGapStart, bestGapStop, bestGapStart);
  }

  _removeSlot(index) {
    if (index < 0 || index >= this._slots.length) return;
    this._markUnsaved();
    this._slots.splice(index, 1);
    this._activeSlotIndex = Math.max(
      0,
      Math.min(index, this._slots.length - 1)
    );
    this._render();
  }

  _render() {
    if (!this.shadowRoot) return;
    const presets = this._getPresets();
    const cardTitle = this._config && this._config.title ? String(this._config.title).trim() : "";

    const gapElements = [];
    let prevStop = -1;
    for (let i = 0; i < this._slots.length; i++) {
      const slot = this._slots[i];
      const gStart = prevStop < 0 ? 0 : prevStop + 1;
      const gStop = slot.start_minute - 1;
      if (gStop >= gStart) {
        gapElements.push({ start_minute: gStart, stop_minute: gStop });
      }
      prevStop = slot.stop_minute;
    }
    const endGStart = prevStop < 0 ? 0 : prevStop + 1;
    const endGStop = 1439;
    if (endGStop >= endGStart) {
      gapElements.push({ start_minute: endGStart, stop_minute: endGStop });
    }

    this.shadowRoot.innerHTML = `
      <style>
        ${SHARED_CARD_STYLES}
        .controls-row {
          display: flex;
          flex-wrap: wrap;
          gap: 12px;
          margin-bottom: 16px;
          width: 100%;
          box-sizing: border-box;
        }
        .control-group {
          flex: 1 1 130px;
          min-width: 0;
          display: flex;
          flex-direction: column;
          gap: 4px;
          box-sizing: border-box;
        }
        .control-group label {
          font-size: 12px;
          color: var(--secondary-text-color, #727272);
          font-weight: 500;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }
        .input-time {
          padding: 6px 8px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, #e0e0e0);
          background: var(--secondary-background-color, #f8fafc);
          color: var(--primary-text-color, #1e293b);
          font-size: 13px;
          font-weight: 600;
          font-family: inherit;
          cursor: pointer;
          transition: border-color 0.15s, box-shadow 0.15s;
          width: 90px;
          max-width: 100%;
          box-sizing: border-box;
          text-align: center;
        }
        .timeline-container {
          margin-bottom: 20px;
          user-select: none;
          touch-action: none;
        }
        .timeline-bar {
          position: relative;
          height: 36px;
          background: var(--secondary-background-color, #e0e0e0);
          border-radius: 8px;
          overflow: visible;
          display: flex;
        }
        .timeline-gap {
          position: absolute;
          height: 100%;
          top: 0;
          cursor: pointer;
          box-sizing: border-box;
          transition: background-color 0.2s, outline 0.2s;
          display: flex;
          align-items: center;
          justify-content: center;
          overflow: hidden;
          background: transparent;
          z-index: 1;
        }
        .timeline-gap:hover {
          background: rgba(59, 130, 246, 0.18);
          outline: 2px dashed var(--primary-color, #3b82f6);
          outline-offset: -2px;
          border-radius: 6px;
          z-index: 5;
        }
        .gap-hover-hint {
          display: flex;
          align-items: center;
          justify-content: center;
          color: var(--primary-color, #3b82f6);
          opacity: 0;
          transition: opacity 0.15s, transform 0.15s;
          pointer-events: none;
        }
        .timeline-gap:hover .gap-hover-hint {
          opacity: 1;
          transform: scale(1.1);
        }
        .gap-hover-hint ha-icon {
          --mdc-icon-size: 20px;
          filter: drop-shadow(0 1px 2px rgba(255, 255, 255, 0.8));
        }
        .timeline-segment {
          height: 100%;
          display: flex;
          align-items: center;
          justify-content: center;
          color: #fff;
          font-size: 11px;
          font-weight: 600;
          text-shadow: 0 1px 2px rgba(0, 0, 0, 0.5);
          transition: background-color 0.2s;
          position: relative;
          box-sizing: border-box;
          border-right: 1px solid rgba(255, 255, 255, 0.2);
          overflow: hidden;
        }
        .timeline-segment ha-icon {
          --mdc-icon-size: 18px;
          filter: drop-shadow(0 1px 2px rgba(0, 0, 0, 0.5));
          pointer-events: none;
        }
        .preset-group {
          display: flex;
          align-items: center;
          gap: 6px;
          flex: 1;
          min-width: 90px;
        }
        .preset-group ha-icon {
          --mdc-icon-size: 20px;
          flex-shrink: 0;
        }
        .timeline-handle {
          position: absolute;
          top: 2px;
          bottom: 2px;
          width: 8px;
          margin-left: -4px;
          background: #ffffff;
          border: 1px solid rgba(0, 0, 0, 0.4);
          border-radius: 4px;
          cursor: ew-resize;
          z-index: 2;
          box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3);
          touch-action: none;
          transition: background-color 0.15s, border-color 0.15s, transform 0.15s;
        }
        .timeline-handle:hover,
        .timeline-handle.dragging {
          background: var(--primary-color, #3b82f6);
          border-color: #2563eb;
          transform: scale(1.15);
          z-index: 3;
        }
        .drag-tooltip {
          position: absolute;
          top: -32px;
          left: 50%;
          transform: translateX(-50%);
          background: rgba(15, 23, 42, 0.9);
          color: #fff;
          padding: 4px 8px;
          border-radius: 6px;
          font-size: 11px;
          font-weight: 600;
          white-space: nowrap;
          pointer-events: none;
          display: none;
          box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.2);
        }
        .timeline-handle:hover .drag-tooltip,
        .timeline-handle.dragging .drag-tooltip {
          display: block;
        }
        .timeline-labels {
          display: flex;
          justify-content: space-between;
          margin-top: 6px;
          font-size: 11px;
          color: var(--secondary-text-color, #727272);
          font-weight: 500;
        }
        .slots-list {
          display: flex;
          flex-direction: column;
          gap: 10px;
          margin-bottom: 16px;
        }
        .slot-item {
          display: flex;
          align-items: center;
          gap: 10px;
          padding: 10px 12px;
          border-radius: 8px;
          background: var(--secondary-background-color, #f9f9f9);
          border: 1px solid var(--divider-color, #e5e7eb);
          flex-wrap: wrap;
          box-sizing: border-box;
          width: 100%;
        }
        .slot-item.active {
          border-color: var(--primary-color, #3b82f6);
        }
        .slot-time {
          display: flex;
          align-items: center;
          gap: 4px;
          flex-shrink: 0;
        }
        .select-preset {
          flex: 1;
          min-width: 90px;
          text-overflow: ellipsis;
        }
        .btn-remove {
          background: transparent !important;
          border: none !important;
          color: #ef4444 !important;
          padding: 0;
          width: 28px;
          height: 28px;
          border-radius: 0;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          margin-left: auto;
          flex-shrink: 0;
          cursor: pointer;
          box-shadow: none !important;
          outline: none !important;
        }
        .btn-remove:hover {
          background: transparent !important;
          color: #dc2626 !important;
          opacity: 0.8;
        }
        .btn-remove ha-icon {
          --mdc-icon-size: 22px;
          color: #ef4444;
        }
        .empty-state-card {
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          padding: 28px 16px;
          border: 2px dashed var(--divider-color, #cbd5e1);
          border-radius: 12px;
          background: var(--secondary-background-color, #f8fafc);
          text-align: center;
          margin-bottom: 16px;
        }
        .empty-icon {
          --mdc-icon-size: 44px;
          color: var(--secondary-text-color, #94a3b8);
          margin-bottom: 10px;
        }
        .empty-title {
          font-size: 15px;
          font-weight: 700;
          color: var(--primary-text-color, #1e293b);
          margin-bottom: 4px;
        }
        .empty-subtitle {
          font-size: 13px;
          color: var(--secondary-text-color, #64748b);
          margin-bottom: 14px;
          max-width: 300px;
          line-height: 1.4;
        }
        @container (max-width: 360px), @media (max-width: 480px) {
          .controls-row {
            flex-direction: column;
            gap: 8px;
          }
          .slot-item {
            flex-direction: column;
            align-items: stretch;
            gap: 8px;
          }
          .slot-time {
            justify-content: space-between;
            width: 100%;
          }
          .input-time {
            flex: 1;
            width: auto;
            max-width: 130px;
          }
          .select-preset {
            width: 100%;
          }
          .btn-remove {
            width: 100%;
            justify-content: center;
            margin-left: 0;
          }
        }
      </style>

      <ha-card>
        ${cardTitle ? `<div class="card-header-title">${escapeHtml(cardTitle)}</div>` : ""}
        ${this._error ? `<div class="alert-error">${escapeHtml(this._error)}</div>` : ""}

        <div class="controls-row">
          <div class="control-group">
            <label>${escapeHtml(this._t("schedule_type"))}</label>
            <select id="select-type">
              <option value="ch" ${this._scheduleType === "ch" ? "selected" : ""}>${escapeHtml(this._t("ch"))}</option>
              <option value="dhw" ${this._scheduleType === "dhw" ? "selected" : ""}>${escapeHtml(this._t("dhw"))}</option>
              <option value="circulation" ${this._scheduleType === "circulation" ? "selected" : ""}>${escapeHtml(this._t("circulation"))}</option>
            </select>
          </div>

          <div class="control-group">
            <label>${escapeHtml(this._t("program_number"))}</label>
            <select id="select-program">
              ${[1, 2, 3, 4, 5, 6, 7, 8]
                .map(
                  (p) =>
                    `<option value="${p}" ${this._programId === p ? "selected" : ""}>${escapeHtml(this._t("program_n", { n: p }))}</option>`
                )
                .join("")}
            </select>
          </div>
        </div>

        <div class="timeline-container">
          <div class="timeline-bar" id="timeline-bar">
            ${
              this._slots.length === 0
                ? `<div class="timeline-gap empty-timeline-gap"
                        style="width: 100%; height: 100%; display: flex; align-items: center; justify-content: center;"
                        title="${escapeHtml(this._t("click_to_add_slot"))}">
                     <div class="gap-hover-hint" style="opacity: 1;">
                       <ha-icon icon="mdi:plus-circle-outline"></ha-icon>
                       <span>${escapeHtml(this._t("empty_program_timeline"))}</span>
                     </div>
                   </div>`
                : `
                  ${gapElements
                    .map((gap) => {
                      const leftPct = ((gap.start_minute / 1440) * 100).toFixed(2);
                      const gapDur = gap.stop_minute - gap.start_minute + 1;
                      const widthPct = ((gapDur / 1440) * 100).toFixed(2);
                      return `
                        <div class="timeline-gap"
                             style="position: absolute; left: ${leftPct}%; width: ${widthPct}%;"
                             data-gap-start="${gap.start_minute}"
                             data-gap-stop="${gap.stop_minute}"
                             title="${escapeHtml(this._t("click_to_add_slot"))}">
                          <div class="gap-hover-hint">
                            <ha-icon icon="mdi:plus"></ha-icon>
                          </div>
                        </div>
                      `;
                    })
                    .join("")}

                  ${this._slots
                    .map((slot, idx) => {
                      const duration = slot.stop_minute - slot.start_minute;
                      const leftPct = ((slot.start_minute / 1440) * 100).toFixed(2);
                      const widthPct = ((duration / 1440) * 100).toFixed(2);
                      const info = this._getPresetInfo(slot.preset_id);
                      return `
                        <div class="timeline-segment"
                             style="position: absolute; left: ${leftPct}%; width: ${widthPct}%; background-color: ${info.color};"
                             title="${escapeHtml(info.name + ": " + minuteToDisplayTime(slot.start_minute) + " - " + minuteToDisplayTime(slot.stop_minute))}"
                             data-idx="${idx}">
                          ${duration >= 30 ? `<ha-icon icon="${info.icon}"></ha-icon>` : ""}
                        </div>
                      `;
                    })
                    .join("")}

                  ${this._slots
                    .map((slot, idx) => {
                      const startPct = ((slot.start_minute / 1440) * 100).toFixed(2);
                      const stopPct = ((slot.stop_minute / 1440) * 100).toFixed(2);
                      return `
                        <div class="timeline-handle"
                             style="left: ${startPct}%;"
                             data-handle-type="slot-start"
                             data-handle-idx="${idx}"
                             title="${escapeHtml(this._t("drag_start_time", { time: minuteToDisplayTime(slot.start_minute) }))}">
                          <div class="drag-tooltip">${minuteToDisplayTime(slot.start_minute)}</div>
                        </div>
                        <div class="timeline-handle"
                             style="left: ${stopPct}%;"
                             data-handle-type="slot-stop"
                             data-handle-idx="${idx}"
                             title="${escapeHtml(this._t("drag_end_time", { time: minuteToDisplayTime(slot.stop_minute) }))}">
                          <div class="drag-tooltip">${minuteToDisplayTime(slot.stop_minute)}</div>
                        </div>
                      `;
                    })
                    .join("")}
                `
            }
          </div>
          <div class="timeline-labels">
            <span>00:00</span>
            <span>06:00</span>
            <span>12:00</span>
            <span>18:00</span>
            <span>24:00</span>
          </div>
        </div>

        <div class="slots-list">
          ${
            this._slots.length === 0
              ? `
                <div class="empty-state-card">
                  <ha-icon icon="mdi:calendar-clock" class="empty-icon"></ha-icon>
                  <div class="empty-title">${escapeHtml(this._t("empty_program_title", { n: this._programId }))}</div>
                  <div class="empty-subtitle">${escapeHtml(this._t("empty_program_info"))}</div>
                  <button type="button" class="btn-primary" id="btn-add-slot-empty">
                    <ha-icon icon="mdi:plus"></ha-icon> ${escapeHtml(this._t("add_slot"))}
                  </button>
                </div>
              `
              : `
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                  <strong style="font-size: 14px;">${escapeHtml(this._t("time_slots", { current: this._slots.length, max: 5 }))}</strong>
                  <button type="button" class="btn-secondary" id="btn-add-slot" style="padding: 6px 12px; font-size: 12px;">
                    ${escapeHtml(this._t("add_slot"))}
                  </button>
                </div>

                ${this._slots
                  .map((slot, idx) => {
                    const info = this._getPresetInfo(slot.preset_id);
                    const minStart = idx > 0 ? this._slots[idx - 1].stop_minute + 1 : 0;
                    const maxStart = slot.stop_minute - 1;
                    const minStop = slot.start_minute + 1;
                    const maxStop =
                      idx < this._slots.length - 1
                        ? this._slots[idx + 1].start_minute - 1
                        : 1440;
                    return `
                      <div class="slot-item ${idx === this._activeSlotIndex ? "active" : ""}">
                        <div class="slot-time">
                          <input type="time" class="input-time input-start" data-idx="${idx}"
                                 min="${minuteToTime(minStart)}"
                                 max="${minuteToTime(maxStart)}"
                                 value="${minuteToTime(slot.start_minute)}">
                          <span>${escapeHtml(this._t("to"))}</span>
                          <input type="time" class="input-time input-stop" data-idx="${idx}"
                                 min="${minuteToTime(minStop)}"
                                 max="${minuteToTime(maxStop)}"
                                 value="${minuteToTime(slot.stop_minute)}">
                        </div>

                        <div class="preset-group">
                          <ha-icon icon="${info.icon}" style="color: ${info.color};"></ha-icon>
                          <select class="select-preset" data-idx="${idx}" style="flex: 1;">
                            ${presets
                              .map(
                                (p) =>
                                  `<option value="${p.id}" ${slot.preset_id === p.id ? "selected" : ""}>${escapeHtml(p.name)}</option>`
                              )
                              .join("")}
                          </select>
                        </div>

                        <button type="button" class="btn-remove" data-idx="${idx}" title="${escapeHtml(this._t("remove"))}">
                          <ha-icon icon="mdi:close"></ha-icon>
                        </button>
                      </div>
                    `;
                  })
                  .join("")}
              `
          }
        </div>

        <div class="btn-row">
          <button type="button" class="${this._hasUnsavedChanges ? "btn-danger" : "btn-secondary"}" id="btn-cancel" ${!this._hasUnsavedChanges || this._loading ? "disabled" : ""}>
            ${this._loading ? '<div class="spinner"></div>' : '<ha-icon icon="mdi:close"></ha-icon>'} ${escapeHtml(this._t("cancel"))}
          </button>

          ${
            this._hasUnsavedChanges
              ? `<button type="button" class="btn-success" id="btn-save" ${this._loading ? "disabled" : ""}>
                   ${this._loading ? '<div class="spinner"></div>' : '<ha-icon icon="mdi:content-save"></ha-icon>'} ${escapeHtml(this._t("save_program"))}
                 </button>`
              : `<button type="button" class="btn-primary" id="btn-save" ${this._loading ? "disabled" : ""}>
                   <ha-icon icon="mdi:check"></ha-icon> ${escapeHtml(this._t("program_saved"))}
                 </button>`
          }
        </div>
      </ha-card>

      ${
        this._confirmModalOpen
          ? `
        <div class="confirm-modal-overlay">
          <div class="confirm-modal-dialog">
            <div class="confirm-modal-title">
              <ha-icon icon="mdi:alert-circle-outline" style="color: #f59e0b;"></ha-icon>
              <span>${escapeHtml(this._t("unsaved_title"))}</span>
            </div>
            <div class="confirm-modal-body">
              ${escapeHtml(
                this._t("unsaved_body_program", {
                  program: this._pendingSwitch ? this._pendingSwitch.newProgramId : this._programId,
                  type: this._t(this._pendingSwitch ? this._pendingSwitch.newType : this._scheduleType),
                })
              )}
            </div>
            <div class="confirm-modal-actions">
              <button type="button" class="btn-primary" id="btn-modal-save" style="justify-content: center;">
                <ha-icon icon="mdi:content-save"></ha-icon> ${escapeHtml(this._t("save_and_switch"))}
              </button>
              <button type="button" class="btn-danger" id="btn-modal-abandon" style="justify-content: center; padding: 10px 16px; font-size: 14px;">
                <ha-icon icon="mdi:delete-outline"></ha-icon> ${escapeHtml(this._t("abandon_and_switch"))}
              </button>
              <button type="button" class="btn-secondary" id="btn-modal-cancel" style="justify-content: center;">
                ${escapeHtml(this._t("cancel"))}
              </button>
            </div>
          </div>
        </div>
      `
          : ""
      }
    `;

    this._attachEvents();
  }

  _attachEvents() {
    const root = this.shadowRoot;
    if (!root) return;

    const selectType = root.querySelector("#select-type");
    if (selectType) {
      selectType.addEventListener("change", (e) => {
        const newType = e.target.value;
        if (newType === this._scheduleType) return;

        if (this._hasUnsavedChanges) {
          selectType.value = this._scheduleType;
          this._pendingSwitch = { newType, newProgramId: this._programId };
          this._confirmModalOpen = true;
          this._render();
        } else {
          this._performSwitch(newType, this._programId);
        }
      });
    }

    const selectProgram = root.querySelector("#select-program");
    if (selectProgram) {
      selectProgram.addEventListener("change", (e) => {
        const newProgId = parseInt(e.target.value, 10);
        if (newProgId === this._programId) return;

        if (this._hasUnsavedChanges) {
          selectProgram.value = this._programId;
          this._pendingSwitch = { newType: this._scheduleType, newProgramId: newProgId };
          this._confirmModalOpen = true;
          this._render();
        } else {
          this._performSwitch(this._scheduleType, newProgId);
        }
      });
    }

    if (this._confirmModalOpen) {
      const btnModalSave = root.querySelector("#btn-modal-save");
      if (btnModalSave) {
        btnModalSave.addEventListener("click", async () => {
          this._confirmModalOpen = false;
          const success = await this._saveProgram();
          if (success !== false && this._pendingSwitch) {
            await this._performSwitch(
              this._pendingSwitch.newType,
              this._pendingSwitch.newProgramId
            );
          }
        });
      }

      const btnModalAbandon = root.querySelector("#btn-modal-abandon");
      if (btnModalAbandon) {
        btnModalAbandon.addEventListener("click", async () => {
          this._confirmModalOpen = false;
          if (this._pendingSwitch) {
            await this._performSwitch(
              this._pendingSwitch.newType,
              this._pendingSwitch.newProgramId
            );
          }
        });
      }

      const btnModalCancel = root.querySelector("#btn-modal-cancel");
      if (btnModalCancel) {
        btnModalCancel.addEventListener("click", () => {
          this._confirmModalOpen = false;
          this._pendingSwitch = null;
          this._render();
        });
      }
    }

    const btnCancel = root.querySelector("#btn-cancel");
    if (btnCancel) {
      btnCancel.addEventListener("click", () => {
        if (this._hasUnsavedChanges) {
          this._loadProgram();
        }
      });
    }

    const btnSave = root.querySelector("#btn-save");
    if (btnSave) {
      btnSave.addEventListener("click", () => this._saveProgram());
    }

    const btnAdd = root.querySelector("#btn-add-slot");
    if (btnAdd) {
      btnAdd.addEventListener("click", () => this._addSlot());
    }

    const btnAddEmpty = root.querySelector("#btn-add-slot-empty");
    if (btnAddEmpty) {
      btnAddEmpty.addEventListener("click", () => this._addSlot());
    }

    const timelineBar = root.querySelector("#timeline-bar");
    if (timelineBar) {
      root.querySelectorAll(".timeline-handle").forEach((handle) => {
        handle.addEventListener("pointerdown", (e) => {
          e.preventDefault();
          const handleType = handle.dataset.handleType;
          const handleIdx = parseInt(handle.dataset.handleIdx, 10);
          if (!this._slots[handleIdx]) return;

          this._isDragging = true;
          handle.classList.add("dragging");
          const tooltip = handle.querySelector(".drag-tooltip");

          try {
            handle.setPointerCapture(e.pointerId);
          } catch (_err) {}

          const onPointerMove = (moveEv) => {
            if (!this._slots[handleIdx]) return;
            const rect = timelineBar.getBoundingClientRect();
            if (!rect.width) return;
            const x = moveEv.clientX - rect.left;
            const pct = Math.max(0, Math.min(1, x / rect.width));
            const rawMin = Math.round(pct * 1440);

            const precision = this._slidingPrecision || 5;
            const snappedMin = Math.round(rawMin / precision) * precision;
            const minDuration = Math.min(5, precision);

            if (handleType === "slot-start") {
              const minBound =
                handleIdx > 0 ? this._slots[handleIdx - 1].stop_minute + 1 : 0;
              const maxBound = this._slots[handleIdx].stop_minute - minDuration;
              const clampedMin = Math.max(minBound, Math.min(maxBound, snappedMin));

              if (this._slots[handleIdx].start_minute !== clampedMin) {
                this._slots[handleIdx].start_minute = clampedMin;
                this._markUnsaved();

                const posPct = ((clampedMin / 1440) * 100).toFixed(2);
                handle.style.left = posPct + "%";
                if (tooltip) tooltip.textContent = minuteToDisplayTime(clampedMin);

                const seg = root.querySelector(
                  '.timeline-segment[data-idx="' + handleIdx + '"]'
                );
                if (seg) {
                  const dur = this._slots[handleIdx].stop_minute - clampedMin;
                  seg.style.left = posPct + "%";
                  seg.style.width = ((dur / 1440) * 100).toFixed(2) + "%";
                }

                const startInput = root.querySelector(
                  '.input-start[data-idx="' + handleIdx + '"]'
                );
                if (startInput) startInput.value = minuteToTime(clampedMin);
              }
            } else if (handleType === "slot-stop") {
              const minBound = this._slots[handleIdx].start_minute + minDuration;
              const maxBound =
                handleIdx < this._slots.length - 1
                  ? this._slots[handleIdx + 1].start_minute - 1
                  : 1440;
              const clampedMin = Math.max(minBound, Math.min(maxBound, snappedMin));

              if (this._slots[handleIdx].stop_minute !== clampedMin) {
                this._slots[handleIdx].stop_minute = clampedMin;
                this._markUnsaved();

                const posPct = ((clampedMin / 1440) * 100).toFixed(2);
                handle.style.left = posPct + "%";
                if (tooltip) tooltip.textContent = minuteToDisplayTime(clampedMin);

                const seg = root.querySelector(
                  '.timeline-segment[data-idx="' + handleIdx + '"]'
                );
                if (seg) {
                  const startPct = (
                    (this._slots[handleIdx].start_minute / 1440) *
                    100
                  ).toFixed(2);
                  const dur = clampedMin - this._slots[handleIdx].start_minute;
                  seg.style.left = startPct + "%";
                  seg.style.width = ((dur / 1440) * 100).toFixed(2) + "%";
                }

                const stopInput = root.querySelector(
                  '.input-stop[data-idx="' + handleIdx + '"]'
                );
                if (stopInput) stopInput.value = minuteToTime(clampedMin);
              }
            }
          };

          const cleanupListeners = () => {
            window.removeEventListener("pointermove", onPointerMove);
            window.removeEventListener("pointerup", onPointerUp);
            window.removeEventListener("pointercancel", onPointerUp);
            this._activeDragCleanup = null;
          };

          const onPointerUp = (upEv) => {
            handle.classList.remove("dragging");
            try {
              if (upEv && upEv.pointerId !== undefined) {
                handle.releasePointerCapture(upEv.pointerId);
              }
            } catch (_err) {}
            cleanupListeners();
            setTimeout(() => {
              this._isDragging = false;
            }, 50);
            this._render();
          };

          this._activeDragCleanup = cleanupListeners;
          window.addEventListener("pointermove", onPointerMove);
          window.addEventListener("pointerup", onPointerUp);
          window.addEventListener("pointercancel", onPointerUp);
        });
      });
    }

    root.querySelectorAll(".timeline-gap").forEach((gapEl) => {
      gapEl.addEventListener("click", (e) => {
        if (this._isDragging) return;

        const gapStartAttr = gapEl.dataset.gapStart;
        const gapStopAttr = gapEl.dataset.gapStop;
        if (gapStartAttr === undefined || gapStopAttr === undefined) {
          this._addSlotInGap(0, 1440, 0);
          return;
        }

        const gapStart = parseInt(gapStartAttr, 10);
        const gapStop = parseInt(gapStopAttr, 10);

        const rect = gapEl.getBoundingClientRect();
        let clickedMin = gapStart;
        if (rect.width > 0) {
          const clickX = e.clientX - rect.left;
          const gapDuration = gapStop - gapStart;
          const offsetMin = Math.round((clickX / rect.width) * gapDuration);
          clickedMin = gapStart + offsetMin;
        }

        this._addSlotInGap(gapStart, gapStop, clickedMin);
      });
    });

    root.querySelectorAll(".btn-remove").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const idx = parseInt(e.currentTarget.dataset.idx, 10);
        this._removeSlot(idx);
      });
    });

    root.querySelectorAll(".input-time").forEach((input) => {
      input.addEventListener("click", (e) => {
        if (typeof e.target.showPicker === "function") {
          try {
            e.target.showPicker();
          } catch (_err) {}
        }
      });
    });

    root.querySelectorAll(".input-start").forEach((input) => {
      input.addEventListener("change", (e) => {
        this._markUnsaved();
        const idx = parseInt(e.target.dataset.idx, 10);
        const minAllowed = idx > 0 ? this._slots[idx - 1].stop_minute + 1 : 0;
        const maxAllowed = this._slots[idx].stop_minute - 1;
        const rawMin = timeToMinute(e.target.value);
        const clampedMin = Math.max(minAllowed, Math.min(maxAllowed, rawMin));

        this._slots[idx].start_minute = clampedMin;
        this._render();
      });
    });

    root.querySelectorAll(".input-stop").forEach((input) => {
      input.addEventListener("change", (e) => {
        this._markUnsaved();
        const idx = parseInt(e.target.dataset.idx, 10);
        const minAllowed = this._slots[idx].start_minute + 1;
        const maxAllowed =
          idx < this._slots.length - 1
            ? this._slots[idx + 1].start_minute - 1
            : 1440;
        const rawMin = timeToMinute(e.target.value);
        const clampedMin = Math.max(minAllowed, Math.min(maxAllowed, rawMin));

        this._slots[idx].stop_minute = clampedMin;
        this._render();
      });
    });

    root.querySelectorAll(".select-preset").forEach((select) => {
      select.addEventListener("change", (e) => {
        this._markUnsaved();
        const idx = parseInt(e.target.dataset.idx, 10);
        this._slots[idx].preset_id = parseInt(e.target.value, 10);
        this._render();
      });
    });
  }
}

class KospelProgramCardEditor extends window.HTMLElement {
  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  setConfig(config) {
    this._config = config;
    this._render();
  }

  _render() {
    if (!this._config || !this._hass) return;

    const schema = [
      {
        name: "title",
        selector: { text: {} },
      },
      {
        name: "device_id",
        selector: {
          device: {
            filter: { integration: "kospel" },
          },
        },
      },
      {
        name: "sliding_precision",
        selector: { number: { min: 1, max: 60, step: 1, mode: "box" } },
      },
    ];

    if (!this._haForm) {
      this.innerHTML = "";
      this._haForm = document.createElement("ha-form");
      this._haForm.addEventListener("value-changed", (ev) => {
        this._config = { ...this._config, ...ev.detail.value };
        this._fireConfigChanged();
      });
      this.appendChild(this._haForm);
    }

    this._haForm.hass = this._hass;
    this._haForm.data = {
      title: "",
      sliding_precision: 5,
      ...this._config,
    };
    this._haForm.schema = schema;
    this._haForm.computeLabel = (field) => {
      if (field.name === "title") return "Card Title";
      if (field.name === "device_id") return "Kospel Device";
      if (field.name === "sliding_precision")
        return "Sliding Precision (minutes, 1-60)";
      return field.name;
    };
  }

  _fireConfigChanged() {
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: this._config },
        bubbles: true,
        composed: true,
      })
    );
  }
}

if (!customElements.get("kospel-program-card")) {
  customElements.define("kospel-program-card", KospelProgramCard);
}
if (!customElements.get("kospel-program-card-editor")) {
  customElements.define("kospel-program-card-editor", KospelProgramCardEditor);
}
});

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "kospel-program-card")) {
  window.customCards.push({
    type: "kospel-program-card",
    name: "Kospel Daily Program Card",
    description: "View and edit Kospel heating daily time slots and presets",
  });
}
