/**
 * API service — handles communication with Flask backend.
 * Uses SSE (Server-Sent Events) for streaming pipeline progress.
 */
import config from '../config';

async function readRefinementStream(response, onStep) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) throw new Error('The connection ended before CORA returned a result.');
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const event = JSON.parse(line.slice(6));
        if (event.type === 'error') throw new Error(event.error);
        if (event.type === 'result') return event;
        onStep(event);
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}

/** Submit a review decision. The final approval streams the automatic stages. */
export async function reviewCohort(payload, onStep) {
  const response = await fetch(config.REVIEW_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (response.ok && response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
    return readRefinementStream(response, onStep);
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(data.error || `CORA returned HTTP ${response.status}.`);
    error.review = data.review;
    throw error;
  }
  return data;
}

export async function downloadCohortPdf({ refined_definition, terminology_mappings, verification_status }) {
  const response = await fetch(config.EXPORT_PDF_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refined_definition, terminology_mappings, verification_status }),
  });

  if (!response.ok || !response.headers.get('Content-Type')?.startsWith('application/pdf')) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error || 'CORA could not export the PDF. Please try again.');
  }

  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = 'cora-cohort-report.pdf';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * Refine a cohort definition using the streaming SSE endpoint.
 *
 * @param {string} userInput - The natural language cohort description.
 * @param {function} onStep - Callback for each pipeline step update: (stepData) => void
 * @param {function} onResult - Callback for the final result: (result) => void
 * @param {function} onError - Callback for errors: (error) => void
 * @returns {function} abort function to cancel the request
 */
export function refineCohortStreaming(userInput, model, onStep, onResult, onError) {
  const controller = new AbortController();

  (async () => {
    try {
      const response = await fetch(config.REFINE_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_input: userInput, model: model }),
        signal: controller.signal,
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        onError(errData.error || `HTTP ${response.status}`);
        return;
      }

      onResult(await readRefinementStream(response, onStep));
    } catch (err) {
      if (err.name !== 'AbortError') {
        onError(err.message);
      }
    }
  })();

  return () => controller.abort();
}

/**
 * Refine a cohort definition using the synchronous endpoint (fallback).
 */
export async function refineCohortSync(userInput, model) {
  const response = await fetch(config.REFINE_SYNC_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_input: userInput, model: model }),
  });

  if (!response.ok) {
    const errData = await response.json().catch(() => ({}));
    throw new Error(errData.error || `HTTP ${response.status}`);
  }

  return response.json();
}

/**
 * Health check.
 */
export async function checkHealth() {
  const response = await fetch(config.HEALTH_ENDPOINT);
  return response.json();
}
