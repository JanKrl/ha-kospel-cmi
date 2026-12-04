import {
  SHARED_CARD_STYLES,
  escapeHtml,
  getCardLanguage,
  getPresetInfo,
  localize,
  minuteToDisplayTime,
  registerWhenHaReady,
  resolveKospelDeviceId,
} from "./kospel-schedule-shared.js";

registerWhenHaReady(() => {
class KospelWeekdayCard extends window.HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._scheduleType = "ch";
    this._schedule = {
      monday: 1,
      tuesday: 1,
      wednesday: 1,
      thursday: 1,
      friday: 1,
      saturday: 2,
      sunday: 2,
    };
    this._loading = false;
    this._error = null;
    this._isSaved = false;
    this._errorTimer = null;
    this._hasUnsavedChanges = false;
    this._confirmModalOpen = false;
    this._pendingSwitch = null;
    this._initialized = false;
    this._programs = {};
  }

  disconnectedCallback() {
    if (this._errorTimer) {
      clearTimeout(this._errorTimer);
      this._errorTimer = null;
    }
  }

  _t(key, placeholders = {}) {
    return localize(key, getCardLanguage(this._config, this._hass), placeholders);
  }

  _getPresetInfo(presetId) {
    return getPresetInfo(this._scheduleType, presetId, (k, p) => this._t(k, p));
  }

  _getBoundaryLabels(slots) {
    if (!slots || slots.length === 0) {
      return [
        { label: "00:00", pct: 0, align: "left" },
        { label: "24:00", pct: 100, align: "right" },
      ];
    }

    const points = [{ min: 0, label: "00:00" }];
    const sortedSlots = [...slots].sort((a, b) => a.start_minute - b.start_minute);
    for (let i = 0; i < sortedSlots.length; i++) {
      const s = sortedSlots[i];
      if (s.start_minute > 0 && s.start_minute < 1440) {
        points.push({ min: s.start_minute, label: minuteToDisplayTime(s.start_minute) });
      }
      if (s.stop_minute > 0 && s.stop_minute < 1440) {
        points.push({ min: s.stop_minute, label: minuteToDisplayTime(s.stop_minute) });
      }
    }
    points.push({ min: 1440, label: "24:00" });

    const uniquePoints = [];
    points.forEach((p) => {
      if (!uniquePoints.some((u) => u.min === p.min)) {
        uniquePoints.push(p);
      }
    });
    uniquePoints.sort((a, b) => a.min - b.min);

    const result = [uniquePoints[0]];
    const MIN_GAP_MINUTES = 135;
    const EDGE_GAP_MINUTES = 195;

    for (let i = 1; i < uniquePoints.length - 1; i++) {
      const candidate = uniquePoints[i];
      const prev = result[result.length - 1];
      const endPoint = uniquePoints[uniquePoints.length - 1];
      const minFromPrev = result.length === 1 ? EDGE_GAP_MINUTES : MIN_GAP_MINUTES;

      if (
        candidate.min - prev.min >= minFromPrev &&
        endPoint.min - candidate.min >= EDGE_GAP_MINUTES
      ) {
        result.push(candidate);
      }
    }

    if (uniquePoints.length > 1) {
      result.push(uniquePoints[uniquePoints.length - 1]);
    }

    return result.map((p) => {
      const pct = ((p.min / 1440) * 100).toFixed(2);
      let align = "center";
      if (p.min <= 60) align = "left";
      else if (p.min >= 1380) align = "right";
      return { label: p.label, pct, align };
    });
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
        this._loadSchedule();
      }
    }
  }

  async _performSwitch(newType) {
    this._confirmModalOpen = false;
    this._pendingSwitch = null;
    this._scheduleType = newType;
    this._hasUnsavedChanges = false;
    this._isSaved = false;
    this._render();

    await this._loadSchedule();
  }

  getCardSize() {
    return 4;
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
      ...(config || {}),
    };
    if (this._config.schedule_type) {
      this._scheduleType = this._config.schedule_type;
    }
    this._render();
  }

  static getStubConfig(hass) {
    return {
      title: "",
      device_id: resolveKospelDeviceId(null, hass),
      schedule_type: "ch",
    };
  }

  static getConfigElement() {
    return document.createElement("kospel-weekday-card-editor");
  }

  _getDeviceId() {
    return resolveKospelDeviceId(this._config, this._hass);
  }

  _normalizeSchedule(raw) {
    const normalized = {};
    const days = [
      "monday",
      "tuesday",
      "wednesday",
      "thursday",
      "friday",
      "saturday",
      "sunday",
    ];
    for (let i = 0; i < days.length; i++) {
      const day = days[i];
      const val = parseInt(raw && raw[day], 10);
      normalized[day] = !isNaN(val) && val >= 1 && val <= 8 ? val : 1;
    }
    return normalized;
  }

  async _loadSchedule() {
    if (!this._hass) return;
    const deviceId = this._getDeviceId();

    this._loading = true;
    this._error = null;
    this._render();

    try {
      const serviceData = {
        schedule_type: this._scheduleType,
      };
      if (deviceId) {
        serviceData.device_id = deviceId;
      }

      const response = await this._hass.callWS({
        type: "call_service",
        domain: "kospel",
        service: "get_weekday_schedule",
        service_data: serviceData,
        return_response: true,
      });

      if (response && response.response) {
        this._schedule = this._normalizeSchedule(response.response);
        this._isSaved = true;
        this._hasUnsavedChanges = false;
      }

      const programPromises = [1, 2, 3, 4, 5, 6, 7, 8].map(async (progId) => {
        try {
          const res = await this._hass.callWS({
            type: "call_service",
            domain: "kospel",
            service: "get_program",
            service_data: {
              schedule_type: this._scheduleType,
              program_id: progId,
              ...(deviceId ? { device_id: deviceId } : {}),
            },
            return_response: true,
          });
          if (res && res.response && Array.isArray(res.response.slots)) {
            return { progId, slots: res.response.slots };
          }
        } catch (_err) {}
        return { progId, slots: [] };
      });

      const programResults = await Promise.all(programPromises);
      this._programs = {};
      programResults.forEach(({ progId, slots }) => {
        this._programs[progId] = slots;
      });
    } catch (err) {
      this._setError(
        this._t("failed_load_schedule", { error: (err && err.message) || err })
      );
    } finally {
      this._loading = false;
      this._render();
    }
  }

  async _saveSchedule() {
    if (!this._hass) return false;
    const deviceId = this._getDeviceId();

    this._loading = true;
    this._error = null;
    this._render();

    try {
      const sanitizedSchedule = this._normalizeSchedule(this._schedule);
      this._schedule = sanitizedSchedule;
      const serviceData = {
        schedule_type: this._scheduleType,
        ...sanitizedSchedule,
      };
      if (deviceId) {
        serviceData.device_id = deviceId;
      }

      await this._hass.callService("kospel", "set_weekday_schedule", serviceData);
      this._isSaved = true;
      this._hasUnsavedChanges = false;
      return true;
    } catch (err) {
      this._isSaved = false;
      this._setError(
        this._t("failed_save_schedule", { error: (err && err.message) || err })
      );
      return false;
    } finally {
      this._loading = false;
      this._render();
    }
  }

  _render() {
    if (!this.shadowRoot) return;
    const cardTitle = this._config && this._config.title ? String(this._config.title).trim() : "";

    const days = [
      { key: "monday", label: this._t("monday") },
      { key: "tuesday", label: this._t("tuesday") },
      { key: "wednesday", label: this._t("wednesday") },
      { key: "thursday", label: this._t("thursday") },
      { key: "friday", label: this._t("friday") },
      { key: "saturday", label: this._t("saturday") },
      { key: "sunday", label: this._t("sunday") },
    ];

    this.shadowRoot.innerHTML = `
      <style>
        ${SHARED_CARD_STYLES}
        .control-group {
          display: flex;
          flex-direction: column;
          gap: 4px;
          margin-bottom: 16px;
          width: 100%;
          box-sizing: border-box;
        }
        .control-group label {
          font-size: 12px;
          color: var(--secondary-text-color, #727272);
          font-weight: 500;
        }
        .days-grid {
          display: flex;
          flex-direction: column;
          gap: 12px;
          margin-bottom: 20px;
        }
        .day-card {
          background: var(--secondary-background-color, #f8fafc);
          border: 1px solid var(--divider-color, #e2e8f0);
          border-radius: 10px;
          padding: 12px 14px;
          box-sizing: border-box;
          overflow: hidden;
        }
        .day-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          margin-bottom: 8px;
          gap: 8px;
        }
        .day-name {
          font-size: 14px;
          font-weight: 700;
          color: var(--primary-text-color, #1e293b);
          white-space: nowrap;
        }
        .select-day-program {
          padding: 6px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, #cbd5e1);
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color, #1e293b);
          font-size: 13px;
          font-weight: 500;
          max-width: 60%;
          min-width: 0;
          box-sizing: border-box;
          text-overflow: ellipsis;
        }
        .day-timeline-container {
          position: relative;
          margin-top: 4px;
        }
        .day-timeline-bar {
          position: relative;
          height: 22px;
          background: var(--secondary-background-color, #e2e8f0);
          border-radius: 6px;
          overflow: hidden;
          display: flex;
          align-items: center;
        }
        .day-timeline-segment {
          height: 100%;
          position: absolute;
          display: flex;
          align-items: center;
          justify-content: center;
          color: #fff;
          font-size: 10px;
          box-sizing: border-box;
          border-right: 1px solid rgba(255, 255, 255, 0.2);
          overflow: hidden;
        }
        .day-timeline-segment ha-icon {
          --mdc-icon-size: 14px;
          filter: drop-shadow(0 1px 2px rgba(0, 0, 0, 0.4));
          pointer-events: none;
        }
        .day-timeline-labels {
          position: relative;
          height: 16px;
          margin-top: 3px;
          font-size: 10px;
          font-weight: 500;
          color: var(--secondary-text-color, #64748b);
        }
        .day-label-item {
          position: absolute;
          top: 0;
          white-space: nowrap;
        }
      </style>

      <ha-card>
        ${cardTitle ? `<div class="card-header-title">${escapeHtml(cardTitle)}</div>` : ""}
        ${this._error ? `<div class="alert-error">${escapeHtml(this._error)}</div>` : ""}

        <div class="control-group">
          <label>${escapeHtml(this._t("schedule_type"))}</label>
          <select id="select-type">
            <option value="ch" ${this._scheduleType === "ch" ? "selected" : ""}>${escapeHtml(this._t("ch"))}</option>
            <option value="dhw" ${this._scheduleType === "dhw" ? "selected" : ""}>${escapeHtml(this._t("dhw"))}</option>
            <option value="circulation" ${this._scheduleType === "circulation" ? "selected" : ""}>${escapeHtml(this._t("circulation"))}</option>
          </select>
        </div>

        <div class="days-grid">
          ${days
            .map((d) => {
              const progId = parseInt(this._schedule[d.key], 10) || 1;
              const slots = (this._programs && this._programs[progId]) || [];
              const boundaryLabels = this._getBoundaryLabels(slots);

              return `
                <div class="day-card">
                  <div class="day-header">
                    <span class="day-name">${escapeHtml(d.label)}</span>
                    <select class="select-day-program" data-day="${d.key}">
                      ${[1, 2, 3, 4, 5, 6, 7, 8]
                        .map(
                          (p) => `
                        <option value="${p}" ${progId === p ? "selected" : ""}>
                          ${escapeHtml(this._t("program_n", { n: p }))}
                        </option>
                      `
                        )
                        .join("")}
                    </select>
                  </div>

                  ${
                    slots.length === 0
                      ? `
                        <div class="day-timeline-container">
                          <div class="day-timeline-bar">
                            <div style="width: 100%; text-align: center; font-size: 11px; font-weight: 500; color: var(--secondary-text-color, #64748b);">
                              ${escapeHtml(this._t("program_n", { n: progId }))} (${escapeHtml(this._t("no_program_timeline"))})
                            </div>
                          </div>
                          <div class="day-timeline-labels">
                            <span class="day-label-item" style="left: 0%;">00:00</span>
                            <span class="day-label-item" style="right: 0%;">24:00</span>
                          </div>
                        </div>
                      `
                      : `
                        <div class="day-timeline-container">
                          <div class="day-timeline-bar">
                            ${slots
                              .map((slot) => {
                                const duration = slot.stop_minute - slot.start_minute;
                                const leftPct = ((slot.start_minute / 1440) * 100).toFixed(2);
                                const widthPct = ((duration / 1440) * 100).toFixed(2);
                                const info = this._getPresetInfo(slot.preset_id);
                                return `
                                  <div class="day-timeline-segment"
                                       style="left: ${leftPct}%; width: ${widthPct}%; background-color: ${info.color};"
                                       title="${escapeHtml(info.name + ": " + minuteToDisplayTime(slot.start_minute) + " - " + minuteToDisplayTime(slot.stop_minute))}">
                                    ${duration >= 60 ? `<ha-icon icon="${info.icon}"></ha-icon>` : ""}
                                  </div>
                                `;
                              })
                              .join("")}
                          </div>
                          <div class="day-timeline-labels">
                            ${boundaryLabels
                              .map((lbl) => {
                                if (lbl.align === "left") {
                                  return `<span class="day-label-item" style="left: 0%;">${lbl.label}</span>`;
                                }
                                if (lbl.align === "right") {
                                  return `<span class="day-label-item" style="right: 0%;">${lbl.label}</span>`;
                                }
                                return `<span class="day-label-item" style="left: ${lbl.pct}%; transform: translateX(-50%);">${lbl.label}</span>`;
                              })
                              .join("")}
                          </div>
                        </div>
                      `
                  }
                </div>
              `;
            })
            .join("")}
        </div>

        <div class="btn-row">
          <button type="button" class="${this._hasUnsavedChanges ? "btn-danger" : "btn-secondary"}" id="btn-cancel" ${!this._hasUnsavedChanges || this._loading ? "disabled" : ""}>
            ${this._loading ? '<div class="spinner"></div>' : '<ha-icon icon="mdi:close"></ha-icon>'} ${escapeHtml(this._t("cancel"))}
          </button>

          ${
            this._hasUnsavedChanges
              ? `<button type="button" class="btn-success" id="btn-save" ${this._loading ? "disabled" : ""}>
                   ${this._loading ? '<div class="spinner"></div>' : '<ha-icon icon="mdi:content-save"></ha-icon>'} ${escapeHtml(this._t("save_schedule"))}
                 </button>`
              : `<button type="button" class="btn-primary" id="btn-save" ${this._loading ? "disabled" : ""}>
                   <ha-icon icon="mdi:check"></ha-icon> ${escapeHtml(this._t("schedule_saved"))}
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
              ${escapeHtml(this._t("unsaved_body_weekday", { type: this._t(this._scheduleType) }))}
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
          this._pendingSwitch = newType;
          this._confirmModalOpen = true;
          this._render();
        } else {
          this._performSwitch(newType);
        }
      });
    }

    if (this._confirmModalOpen) {
      const btnModalSave = root.querySelector("#btn-modal-save");
      if (btnModalSave) {
        btnModalSave.addEventListener("click", async () => {
          this._confirmModalOpen = false;
          const success = await this._saveSchedule();
          if (success !== false && this._pendingSwitch) {
            await this._performSwitch(this._pendingSwitch);
          }
        });
      }

      const btnModalAbandon = root.querySelector("#btn-modal-abandon");
      if (btnModalAbandon) {
        btnModalAbandon.addEventListener("click", async () => {
          this._confirmModalOpen = false;
          if (this._pendingSwitch) {
            await this._performSwitch(this._pendingSwitch);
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
          this._loadSchedule();
        }
      });
    }

    const btnSave = root.querySelector("#btn-save");
    if (btnSave) {
      btnSave.addEventListener("click", () => this._saveSchedule());
    }

    root.querySelectorAll(".select-day-program").forEach((select) => {
      select.addEventListener("change", (e) => {
        this._markUnsaved();
        const day = e.target.dataset.day;
        this._schedule[day] = parseInt(e.target.value, 10);
        this._render();
      });
    });
  }
}

class KospelWeekdayCardEditor extends window.HTMLElement {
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
      ...this._config,
    };
    this._haForm.schema = schema;
    this._haForm.computeLabel = (field) => {
      if (field.name === "title") return "Card Title";
      if (field.name === "device_id") return "Kospel Device";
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

if (!customElements.get("kospel-weekday-card")) {
  customElements.define("kospel-weekday-card", KospelWeekdayCard);
}
if (!customElements.get("kospel-weekday-card-editor")) {
  customElements.define("kospel-weekday-card-editor", KospelWeekdayCardEditor);
}
});

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "kospel-weekday-card")) {
  window.customCards.push({
    type: "kospel-weekday-card",
    name: "Kospel Weekday Schedule Card",
    description: "Assign Kospel Daily Programs 1-8 to days of the week",
  });
}
