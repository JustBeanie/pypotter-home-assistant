const API = "/api/pypotter/";
const IMAGE_TYPES = new Set(["image/png", "image/jpeg"]);
const styles = `
  :host {
    display: block;
    color: var(--primary-text-color, #212529);
    font-family: var(--paper-font-body1_-_font-family, inherit);
    font-size: 14px;
    line-height: 1.5;
  }
  [hidden] { display: none !important; }
  .content { display: grid; gap: 16px; min-width: 0; padding: 18px; }
  .heading { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; }
  h2 { margin: 0; font-size: 20px; line-height: 1.3; font-weight: 600; text-wrap: balance; }
  p { margin: 0; text-wrap: pretty; }
  form, .field, .samples { display: grid; gap: 8px; min-width: 0; }
  form { gap: 14px; }
  label { font-weight: 500; }
  button, input, select { font: inherit; color: inherit; min-width: 0; }
  select, input[type=text] {
    padding: 8px 10px;
    min-height: 42px;
    box-sizing: border-box;
    width: 100%;
    border: 1px solid var(--divider-color, #bcc4c8);
    border-radius: 8px;
    background: var(--card-background-color, #ffffff);
  }
  input[type=file] { width: 100%; }
  input::file-selector-button, button {
    min-height: 40px;
    border: 0;
    padding: 6px 12px;
    font: inherit;
    font-weight: 500;
    cursor: pointer;
    border-radius: 8px;
    background: var(--secondary-background-color, #ecf0f1);
    color: var(--primary-text-color, #212529);
  }
  button { justify-self: start; }
  button[type=submit] {
    background: var(--primary-color, #087c9c);
    color: var(--text-primary-color, #ffffff);
    min-height: 44px;
  }
  button:disabled, input:disabled, select:disabled { opacity: 0.55; cursor: default; }
  button:focus-visible, input:focus-visible, select:focus-visible {
    outline: 2px solid var(--primary-color, #087c9c);
    outline-offset: 2px;
  }
  canvas {
    display: block;
    width: min(100%, 280px);
    aspect-ratio: 1;
    background: #111518;
    border-radius: 8px;
    touch-action: none;
  }
  .muted { color: var(--secondary-text-color, #536168); }
  .error { color: var(--error-color, #bc2828); }
  #body > .result { margin-top: 14px; }
  .result { border-top: 1px solid var(--divider-color, #dce0e2); padding-top: 12px; }
  .rows { list-style: none; padding: 0; margin: 0; }
  .row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 4px 14px;
    padding: 10px 0;
    border-top: 1px solid var(--divider-color, #dce0e2);
  }
  .row strong, .row small { display: block; overflow-wrap: anywhere; }
  .row small, time { color: var(--secondary-text-color, #536168); font-size: 12px; }
  .sample { display: flex; justify-content: space-between; gap: 8px; align-items: center; overflow-wrap: anywhere; }
  .sample img { width: 44px; height: 44px; border-radius: 4px; }
  .sample button { flex-shrink: 0; }
`;

function label(spell) {
  return spell.replaceAll("_", " ").replace(/^./, (first) => first.toUpperCase());
}

function confidenceText(value) {
  return value == null ? "" : Math.round(value * 100) + "% confidence";
}

function text(element, value) {
  if (element.textContent !== value) element.textContent = value;
}

async function api(hass, path, payload) {
  const response = await hass.fetchWithAuth(API + path, payload === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(error?.message ?? (response.status === 403
      ? "Your Home Assistant account cannot perform this action."
      : "PyPotter is unavailable. Check the integration settings."));
  }
  return response.json();
}

function spellOptions(select, spells, prompt) {
  const list = spells.join(",");
  if (select.dataset.spells === list) return;
  select.dataset.spells = list;
  const previous = select.value;
  select.replaceChildren(new Option(prompt, ""), ...spells.map((spell) => new Option(label(spell), spell)));
  if (spells.includes(previous)) select.value = previous;
}

async function imageData(file, maxBytes) {
  if (!IMAGE_TYPES.has(file.type)) throw new Error("Choose PNG or JPEG images.");
  if (!file.size || file.size > maxBytes) throw new Error("Choose a smaller, non-empty image.");
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("Could not read the selected image."));
    reader.readAsDataURL(file);
  });
}

class InstanceEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>` + styles + `</style>
      <div class="field"><label for="instance">PyPotter instance</label>
      <select id="instance"></select><p class="muted" role="status"></p></div>`;
    this.select = this.shadowRoot.querySelector("select");
    this.status = this.shadowRoot.querySelector("p");
    this.select.addEventListener("change", () => {
      this.dispatchEvent(new CustomEvent("config-changed", {
        bubbles: true,
        composed: true,
        detail: { config: { ...this.config, instance: this.select.value } },
      }));
    });
  }

  setConfig(config) {
    this.config = config;
    this.render();
  }

  set hass(hass) {
    if (this.connection === hass.connection) return;
    this.connection = hass.connection;
    api(hass, "instances").then(({ instances }) => {
      this.instances = instances;
      this.render();
    }).catch((error) => {
      text(this.status, error.message);
    });
  }

  render() {
    const instances = this.instances ?? [];
    this.select.replaceChildren(
      new Option("Choose an instance", ""),
      ...instances.map(({ id, name }) => new Option(name, id)),
    );
    const selected = this.config?.instance ?? "";
    if (selected && !instances.some(({ id }) => id === selected)) {
      this.select.add(new Option("Previously selected instance", selected));
    }
    this.select.value = selected;
    text(this.status, this.instances && !instances.length
      ? "Add PyPotter in Devices & services to configure this card." : "");
  }
}

class PyPotterCard extends HTMLElement {
  constructor(title, markup, header = "") {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>` + styles + `</style>
      <ha-card><section class="content">
      <div class="heading"><h2>` + title + `</h2>` + header + `</div>
      <p class="muted" id="setup" role="status"></p>
      <div id="body" hidden>` + markup + `</div>
      <p class="error" id="error" role="alert" hidden></p>
      </section></ha-card>`;
    this.body = this.element("body");
    this.setup = this.element("setup");
    this.error = this.element("error");
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return { rows: "auto", columns: 12, min_columns: 6 };
  }

  static getConfigElement() {
    return document.createElement("pypotter-card-editor");
  }

  static async getStubConfig(hass) {
    try {
      const { instances } = await api(hass, "instances");
      return { instance: instances[0]?.id ?? "" };
    } catch {
      return { instance: "" };
    }
  }

  element(id) {
    return this.shadowRoot.getElementById(id);
  }

  setConfig(config) {
    if (this.config?.instance === config.instance && this.config) return;
    this.config = config;
    this.snapshot = null;
    this.reset?.();
    this.showError("");
    this.body.hidden = true;
    this.setup.hidden = false;
    text(this.setup, config.instance ? "Connecting to PyPotter…" : "Choose a PyPotter instance in the card editor.");
    void this.refresh();
  }

  set hass(hass) {
    const previous = this.ha;
    this.ha = hass;
    const watch = [this.snapshot?.event_entity_id, this.snapshot?.connection_entity_id];
    if (!previous || watch.some((id) => id && previous.states[id] !== hass.states[id])) {
      void this.refresh();
    }
  }

  connectedCallback() {
    void this.refresh();
    this.poll = setInterval(() => void this.refresh(), 20_000);
  }

  disconnectedCallback() {
    clearInterval(this.poll);
  }

  showError(message) {
    text(this.error, message);
    this.error.hidden = !message;
  }

  async refresh() {
    if (!this.isConnected || !this.ha || !this.config?.instance) return;
    if (this.refreshing) {
      this.refreshAgain = true;
      return;
    }
    const instance = this.config.instance;
    this.refreshing = true;
    try {
      const snapshot = await api(this.ha, encodeURIComponent(instance) + "/snapshot");
      if (this.config.instance !== instance) return;
      this.snapshot = snapshot;
      this.body.hidden = false;
      this.setup.hidden = true;
      this.renderSnapshot(snapshot);
    } catch (error) {
      if (this.config.instance !== instance) return;
      if (!this.snapshot) {
        this.body.hidden = true;
        this.setup.hidden = false;
        text(this.setup, error.message);
      } else {
        this.snapshot = { ...this.snapshot, api_online: false, mqtt_online: false };
        this.renderSnapshot(this.snapshot);
      }
    } finally {
      this.refreshing = false;
      if (this.refreshAgain) {
        this.refreshAgain = false;
        void this.refresh();
      }
    }
  }

  async send(operation, prepare) {
    if (!this.snapshot || this.busy) return;
    const instance = this.config.instance;
    this.showError("");
    this.busy = true;
    this.renderSnapshot(this.snapshot);
    try {
      const payload = await prepare(this.snapshot.max_image_bytes);
      if (this.config.instance !== instance) return;
      if (new Blob([JSON.stringify(payload)]).size > this.snapshot.max_request_body_bytes) {
        throw new Error("Choose fewer or smaller images.");
      }
      const result = await api(this.ha, encodeURIComponent(instance) + "/" + operation, payload);
      if (this.config.instance === instance) return result;
    } catch (error) {
      if (this.config.instance === instance) this.showError(error.message);
    } finally {
      this.busy = false;
      if (this.snapshot) this.renderSnapshot(this.snapshot);
      void this.refresh();
    }
  }
}

class CastCard extends PyPotterCard {
  constructor() {
    super("Cast spell", `<form>
      <p class="muted" id="availability" role="status" hidden></p>
      <div class="field"><label for="spell">Trained spell</label><select id="spell"></select></div>
      <div class="field"><label for="image">Or upload a gesture image</label>
      <input id="image" type="file" accept="image/png,image/jpeg"></div>
      <button id="cast" type="submit">Cast spell</button>
      <p id="result" class="result" role="status" hidden></p>
      </form>`);
    this.spell = this.element("spell");
    this.image = this.element("image");
    this.submit = this.element("cast");
    this.result = this.element("result");
    this.spell.addEventListener("change", () => {
      if (this.spell.value) this.image.value = "";
      this.refreshControls();
    });
    this.image.addEventListener("change", () => {
      if (this.image.files.length) this.spell.value = "";
      this.refreshControls();
    });
    this.shadowRoot.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      if (this.submit.disabled) return;
      this.result.hidden = true;
      const spell = this.spell.value;
      const file = this.image.files[0];
      const result = await this.send("cast", async (maxBytes) =>
        spell ? { spell } : { image_base64: await imageData(file, maxBytes) });
      if (result) {
        text(this.result, [label(result.spell) + " saved", confidenceText(result.confidence)]
          .filter(Boolean).join(" · "));
        this.result.hidden = false;
      }
    });
  }

  reset() {
    this.spell.value = "";
    this.image.value = "";
    this.result.hidden = true;
  }

  refreshControls() {
    if (!this.snapshot) return;
    const { can_cast, api_online } = this.snapshot;
    const blocked = !can_cast || !api_online || this.busy;
    this.spell.disabled = this.image.disabled = blocked;
    this.submit.disabled = blocked || (!this.spell.value && !this.image.files.length);
    text(this.submit, this.busy ? "Casting…" : "Cast spell");
  }

  renderSnapshot(snapshot) {
    spellOptions(this.spell, snapshot.spells, "Choose a spell");
    const message = !snapshot.can_cast ? "Your Home Assistant account cannot cast spells."
      : !snapshot.api_online ? "The PyPotter API is offline."
      : !snapshot.mqtt_online ? "Casts can be saved while MQTT is offline. Automations will only receive live events." : "";
    const element = this.element("availability");
    text(element, message);
    element.hidden = !message;
    this.refreshControls();
  }
}

class TrainingCard extends PyPotterCard {
  getCardSize() {
    return 13;
  }

  constructor() {
    super("Train a gesture", `<form>
      <div class="field"><label for="spell">Spell to train</label><select id="spell"></select></div>
      <div class="field" id="new-spell"><label for="name">New spell name</label>
      <input id="name" type="text" maxlength="48" autocomplete="off"></div>
      <div class="field">
        <p id="draw-label">Draw a wand path</p>
        <canvas id="path" width="300" height="300" aria-labelledby="draw-label" aria-describedby="draw-help"></canvas>
        <p id="draw-help" class="muted">Each mouse or touch stroke adds one example.</p>
      </div>
      <div class="field"><label for="files">Or upload gesture images</label>
      <input id="files" type="file" accept="image/png,image/jpeg" multiple></div>
      <ul id="samples" class="rows samples" aria-label="Training examples" hidden></ul>
      <p id="count" class="muted" role="status"></p>
      <button id="save" type="submit">Save training examples</button>
      </form><p id="access" class="muted" role="status" hidden></p>
      <p id="result" class="result" role="status" hidden></p>`);
    this.form = this.shadowRoot.querySelector("form");
    this.spell = this.element("spell");
    this.nameInput = this.element("name");
    this.canvas = this.element("path");
    this.context = this.canvas.getContext("2d");
    this.files = this.element("files");
    this.samples = [];
    this.clearPad();
    this.bindPad();
    this.spell.addEventListener("change", () => this.updateTrainingControls());
    this.nameInput.addEventListener("input", () => this.updateTrainingControls());
    this.files.addEventListener("change", () => {
      const files = [...this.files.files];
      this.files.value = "";
      if (files.length + this.samples.length > 5) {
        this.showError("Save up to five examples at a time.");
        return;
      }
      this.showError("");
      this.samples.push(...files.map((file) => ({ file, name: file.name })));
      this.renderSamples();
    });
    this.form.addEventListener("submit", (event) => void this.train(event));
  }

  reset() {
    this.samples = [];
    this.nameInput.value = this.spell.value = this.files.value = "";
    this.element("result").hidden = true;
    this.clearPad();
    this.renderSamples();
  }

  async train(event) {
    event.preventDefault();
    if (this.element("save").disabled) return;
    const resultElement = this.element("result");
    resultElement.hidden = true;
    const name = this.spell.value || this.nameInput.value.trim();
    const samples = [...this.samples];
    const result = await this.send("train", async (maxBytes) => ({
      name,
      images: await Promise.all(samples.map((sample) => sample.image ?? imageData(sample.file, maxBytes))),
    }));
    if (!result) return;
    this.samples = [];
    this.nameInput.value = "";
    this.snapshot.spells = [...new Set([...this.snapshot.spells, result.spell])].sort();
    this.renderSnapshot(this.snapshot);
    this.spell.value = result.spell;
    this.renderSamples();
    text(resultElement, result.added + (result.added === 1 ? " example" : " examples") + " saved for " + label(result.spell) + ".");
    resultElement.hidden = false;
  }

  clearPad() {
    if (!this.context) return;
    this.context.fillStyle = "#000";
    this.context.fillRect(0, 0, this.canvas.width, this.canvas.height);
  }

  bindPad() {
    const canvas = this.canvas;
    const point = (event) => {
      const box = canvas.getBoundingClientRect();
      return [(event.clientX - box.left) * canvas.width / box.width,
        (event.clientY - box.top) * canvas.height / box.height];
    };
    canvas.addEventListener("pointerdown", (event) => {
      if (!this.context || this.pointer !== undefined || this.drawingBlocked() || event.button !== 0) return;
      this.pointer = event.pointerId;
      this.moved = false;
      this.clearPad();
      canvas.setPointerCapture(event.pointerId);
      this.context.strokeStyle = "#fff";
      this.context.lineWidth = 16;
      this.context.lineCap = this.context.lineJoin = "round";
      this.context.beginPath();
      this.context.moveTo(...point(event));
    });
    canvas.addEventListener("pointermove", (event) => {
      if (this.pointer !== event.pointerId) return;
      this.context.lineTo(...point(event));
      this.context.stroke();
      this.moved = true;
    });
    canvas.addEventListener("pointerup", (event) => {
      if (this.pointer !== event.pointerId) return;
      this.pointer = undefined;
      if (this.moved && !this.drawingBlocked()) {
        this.samples.push({ image: canvas.toDataURL("image/png"), name: "Drawn gesture" });
        this.showError("");
        this.renderSamples();
      }
      this.clearPad();
    });
    for (const eventName of ["pointercancel", "lostpointercapture"]) {
      canvas.addEventListener(eventName, (event) => {
        if (this.pointer !== event.pointerId) return;
        this.pointer = undefined;
        this.clearPad();
      });
    }
  }

  drawingBlocked() {
    return !this.snapshot?.can_train || !this.snapshot?.api_online || this.busy || this.samples.length >= 5;
  }

  updateTrainingControls() {
    this.element("new-spell").hidden = !!this.spell.value;
    const blocked = !this.snapshot?.can_train || !this.snapshot?.api_online || this.busy;
    this.nameInput.disabled = this.spell.disabled = blocked;
    this.files.disabled = this.drawingBlocked();
    this.canvas.setAttribute("aria-disabled", String(!!this.drawingBlocked()));
    const submit = this.element("save");
    submit.disabled = blocked || !this.samples.length || !(this.spell.value || this.nameInput.value.trim());
    text(submit, this.busy ? "Saving…" : "Save training examples");
    for (const button of this.element("samples").querySelectorAll("button")) button.disabled = !!this.busy;
  }

  renderSamples() {
    const list = this.element("samples");
    list.replaceChildren(...this.samples.map((sample, index) => {
      const item = document.createElement("li");
      item.className = "sample";
      if (sample.image) {
        const preview = document.createElement("img");
        preview.alt = "Drawn gesture " + (index + 1);
        preview.src = sample.image;
        item.append(preview);
      } else {
        const name = document.createElement("span");
        name.textContent = sample.name;
        item.append(name);
      }
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", "Remove example " + (index + 1));
      remove.addEventListener("click", () => {
        this.samples.splice(index, 1);
        this.showError("");
        this.renderSamples();
      });
      item.append(remove);
      return item;
    }));
    list.hidden = !this.samples.length;
    text(this.element("count"), this.samples.length + " of 5 examples ready");
    this.updateTrainingControls();
  }

  renderSnapshot(snapshot) {
    const access = this.element("access");
    const message = !snapshot.can_train ? "Training requires a Home Assistant administrator."
      : !snapshot.api_online ? "The PyPotter API is offline." : "";
    this.form.hidden = !snapshot.can_train;
    access.hidden = !message;
    text(access, message);
    spellOptions(this.spell, snapshot.spells, "Create a new spell");
    this.updateTrainingControls();
  }
}

class HistoryCard extends PyPotterCard {
  getCardSize() {
    return 2 + (this.snapshot?.history.length ?? 4);
  }

  constructor() {
    super("Cast history", `<p id="empty" class="muted">No saved casts yet.</p>
      <ol class="rows" id="history" aria-label="Recent casts"></ol>`,
      `<span id="connection" class="muted" role="status"></span>`);
  }

  renderSnapshot(snapshot) {
    text(this.element("connection"), snapshot.mqtt_online ? "MQTT connected" : "MQTT offline");
    const empty = this.element("empty");
    empty.hidden = !!snapshot.history.length;
    text(empty, snapshot.api_online ? "No saved casts yet." : "Cast history is unavailable.");
    const format = new Intl.DateTimeFormat(this.ha.locale?.language ?? this.ha.language, {
      dateStyle: "short", timeStyle: "short",
    });
    this.element("history").replaceChildren(...snapshot.history.map((cast) => {
      const row = document.createElement("li");
      row.className = "row";
      const info = document.createElement("div");
      const spell = document.createElement("strong");
      spell.textContent = label(cast.spell);
      const detail = document.createElement("small");
      const source = { spell: "Selected spell", image: "Uploaded gesture", camera: "IR camera" }[cast.source] ?? cast.source;
      detail.textContent = [source, confidenceText(cast.confidence)].filter(Boolean).join(" · ");
      info.append(spell, detail);
      const time = document.createElement("time");
      time.dateTime = cast.created_at;
      time.textContent = format.format(new Date(cast.created_at));
      row.append(info, time);
      return row;
    }));
  }
}

if (!customElements.get("pypotter-card-editor")) {
  customElements.define("pypotter-card-editor", InstanceEditor);
}

const cards = [
  ["pypotter-cast-card", CastCard, "PyPotter cast spell", "Cast a trained spell or recognize a gesture image."],
  ["pypotter-training-card", TrainingCard, "PyPotter training", "Draw and upload gesture examples for a spell."],
  ["pypotter-history-card", HistoryCard, "PyPotter cast history", "See recent spells and the live connection status."],
];

window.customCards ??= [];
for (const [type, card, name, description] of cards) {
  if (!customElements.get(type)) {
    customElements.define(type, card);
    window.customCards.push({ type, name, description, preview: true });
  }
}
