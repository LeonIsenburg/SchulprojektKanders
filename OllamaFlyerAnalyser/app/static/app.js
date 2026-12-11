const form = document.querySelector('#upload-form');
const fileInput = document.querySelector('#file');
const preview = document.querySelector('#preview');
const output = document.querySelector('#json-output');
const status = document.querySelector('#status');
const analyzeButton = document.querySelector('#analyze');
const copyButton = document.querySelector('#copy');
const downloadButton = document.querySelector('#download');
const forwardButton = document.querySelector('#forward');
const templateInput = document.querySelector('#template');
const loadTemplateButton = document.querySelector('#load-template');
let analysis = null;
let busy = false;
let forwarded = false;
let backendConfigured = false;
let maxUploadMb = 10;
let previewUrl = null;

function message(text, error = false) {
  status.textContent = text;
  status.dataset.error = String(error);
}

function isEventAnalysis(value) {
  const fields = ['name', 'type', 'events', 'artists', 'tickets', 'organizer',
    'ageRestriction', 'description', 'website', 'socials', 'extraInfo'];
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    && Object.keys(value).length === fields.length && fields.every(key => Object.hasOwn(value, key));
}

function hasData(value, emptyValues = false) {
  if (Array.isArray(value)) return value.some(child => hasData(child, emptyValues));
  if (isEventAnalysis(value)) {
    return Object.entries(value).some(([key, child]) =>
      (key !== 'type' || child !== 'OTHER') && hasData(child, true));
  }
  if (value !== null && typeof value === 'object') {
    return Object.values(value).some(child => hasData(child, emptyValues));
  }
  return value !== null && value !== '' && !(emptyValues && value === false);
}

function analysisEvents() {
  if (isEventAnalysis(analysis)) return analysis.events;
  return Array.isArray(analysis) ? analysis : analysis ? [analysis] : [];
}

function canForward() {
  return analysis !== null && hasData(analysis);
}

function updateButtons() {
  fileInput.disabled = busy;
  templateInput.disabled = busy;
  loadTemplateButton.disabled = busy;
  analyzeButton.disabled = busy;
  copyButton.disabled = busy || analysis === null;
  downloadButton.disabled = busy || analysis === null;
  forwardButton.disabled = busy || !backendConfigured || !canForward() || forwarded;
  forwardButton.textContent = forwarded ? 'An Backend gesendet' : 'Ans Backend senden';
}

async function readResponse(response) {
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    throw new Error(typeof detail === 'string' ? detail : `Anfrage fehlgeschlagen (HTTP ${response.status}).`);
  }
  if (body === null) throw new Error('Der Service hat kein JSON zurückgegeben.');
  return body;
}

async function loadConfiguration() {
  try {
    const config = await readResponse(await fetch('/health'));
    backendConfigured = config.backend_configured;
    maxUploadMb = config.max_upload_mb;
    document.querySelector('#model-name').textContent = config.model;
    document.querySelector('#reasoning-hint').textContent = config.reasoning_enabled
      ? 'Reasoning ist aktiviert. Bitte das Ergebnis mit dem Original abgleichen.'
      : 'Reasoning ist deaktiviert. Bitte das Ergebnis mit dem Original abgleichen.';
    document.querySelector('#upload-help').textContent = `JPEG, PNG oder WebP · bis ${maxUploadMb} MiB · bis 20 Megapixel`;
    document.querySelector('#backend-hint').textContent = backendConfigured
      ? 'Die Weitergabe sendet das angezeigte JSON an das konfigurierte Backend.'
      : 'Zum Testen der Weitergabe BACKEND_URL in .env setzen und den Container neu erstellen.';
  } catch (error) {
    document.querySelector('#backend-hint').textContent = 'Service-Konfiguration konnte nicht geladen werden. Seite erneut laden.';
    message(error.message, true);
  }
  updateButtons();
}

fileInput.addEventListener('change', () => {
  analysis = null;
  forwarded = false;
  output.textContent = 'Nach der Analyse erscheinen hier die Veranstaltungsdaten.';
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = null;
  preview.hidden = true;
  preview.removeAttribute('src');
  const file = fileInput.files[0];
  if (file) {
    if (file.size > maxUploadMb * 1024 * 1024) {
      message(`Das Bild darf höchstens ${maxUploadMb} MiB groß sein.`, true);
      fileInput.value = '';
    } else {
      previewUrl = URL.createObjectURL(file);
      preview.src = previewUrl;
      preview.hidden = false;
      message(`${file.name} ist bereit zur Analyse.`);
    }
  } else {
    message('Bereit für dein Banner.');
  }
  updateButtons();
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (busy || !fileInput.files[0]) return;
  const body = new FormData();
  body.append('file', fileInput.files[0]);
  if (templateInput.value.trim()) {
    try {
      JSON.parse(templateInput.value);
    } catch {
      message('Die Extraktionsvorlage enthält kein gültiges JSON.', true);
      return;
    }
    body.append('template', templateInput.value);
  }
  analysis = null;
  forwarded = false;
  busy = true;
  updateButtons();
  output.textContent = 'Das Banner wird analysiert …';
  message('Die Analyse läuft. Das kann einige Minuten dauern.');
  try {
    analysis = await readResponse(await fetch('/api/analyze', { method: 'POST', body }));
    output.textContent = JSON.stringify(analysis, null, 2);
    const count = analysisEvents().filter(value => hasData(value)).length;
    if (isEventAnalysis(analysis)) {
      message(count ? `Analyse abgeschlossen: ${count} Termin${count === 1 ? '' : 'e'} oder Veranstaltungsort${count === 1 ? '' : 'e'} erkannt.`
        : hasData(analysis) ? 'Veranstaltungsdaten erkannt; keine Termine oder Orte sicher lesbar.' : 'Keine Daten sicher erkannt.');
    } else {
      message(count ? `Analyse abgeschlossen: ${count} Ergebnis${count === 1 ? '' : 'se'}. Unbekannte Angaben bleiben leer.`
        : 'Keine Daten sicher erkannt.');
    }
  } catch (error) {
    const detail = error.message || 'Die Anfrage ist fehlgeschlagen.';
    output.textContent = `Analyse fehlgeschlagen:\n\n${detail}`;
    message(detail, true);
  } finally {
    busy = false;
    updateButtons();
  }
});

loadTemplateButton.addEventListener('click', async () => {
  try {
    const result = await readResponse(await fetch('/api/template'));
    templateInput.value = JSON.stringify(result.template, null, 2);
  } catch (error) {
    message(error.message, true);
  }
});

copyButton.addEventListener('click', async () => {
  if (!analysis) return;
  try {
    await navigator.clipboard.writeText(JSON.stringify(analysis, null, 2));
    message('JSON kopiert.');
  } catch {
    message('Kopieren nicht möglich. JSON markieren oder als Datei speichern.', true);
  }
});

downloadButton.addEventListener('click', () => {
  if (!analysis) return;
  const blob = new Blob([JSON.stringify(analysis, null, 2) + '\n'], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'event-data.json';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

forwardButton.addEventListener('click', async () => {
  if (busy || forwarded || !backendConfigured || !canForward()) return;
  busy = true;
  updateButtons();
  message('Veranstaltungsdaten werden ans Backend gesendet …');
  try {
    const result = await readResponse(await fetch('/api/forward', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(analysis),
    }));
    forwarded = true;
    message(`Das Backend hat den Empfang bestätigt (HTTP ${result.backend_status}).`);
  } catch (error) {
    message(error.message, true);
  } finally {
    busy = false;
    updateButtons();
  }
});

loadConfiguration();
