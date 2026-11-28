import { check } from 'k6';
import { b64encode } from 'k6/encoding';
import exec from 'k6/execution';
import http from 'k6/http';
import { Rate, Trend } from 'k6/metrics';

const base = (__ENV.BASE || 'http://127.0.0.1:8766').replace(/\/$/, '');
const mode = __ENV.MODE || 'mixed';
const rate = Number(__ENV.RATE || 1);
const duration = __ENV.DURATION || '30s';
const vus = Number(__ENV.VUS || 48);

if (!['mixed', 'heavy'].includes(mode) || !Number.isInteger(rate) || rate < 1 ||
    !Number.isInteger(vus) || vus < 1) {
  throw new Error('MODE=mixed|heavy, RATE and VUS must be positive integers.');
}

const clientTime = new Trend('client_time_ms', true);
const serverTime = new Trend('server_time_ms', true);
const sqlTime = new Trend('sql_time_ms', true);
const unexpected = new Rate('unexpected_responses');
const successCodes = http.expectedStatuses(200);
const bookingCodes = http.expectedStatuses(201, 409);

export const options = {
  scenarios: {
    [mode]: {
      executor: 'constant-arrival-rate',
      rate,
      timeUnit: '1s',
      duration,
      preAllocatedVUs: vus,
      maxVUs: vus,
      gracefulStop: '30s',
    },
  },
  thresholds: {
    client_time_ms: ['p(95)<500'],
    unexpected_responses: ['rate<0.01'],
  },
  summaryTrendStats: ['med', 'p(95)', 'max', 'count'],
};

// The working fixture has stable IDs. Start bookings beyond its last existing
// appointment. The exceptional occupied slot represents a stale selection.
const operations = [
  { name: 'list', weight: 38, path: (i) => `/api/appointments?page=${1 + i % 3}&size=20&status=booked` },
  { name: 'detail', weight: 26, path: (i) => `/api/appointments/${1 + i % 60000}` },
  { name: 'services', weight: 14, path: () => '/api/services' },
  { name: 'slots', weight: 10, path: () => '/api/slots?service_id=3' },
  { name: 'book', weight: 6, path: () => '/api/appointments', body: (i) => ({
    slot_id: i % 19 === 0 ? 42 : 150001 + i % 49999, service_id: 3,
  }) },
  { name: 'cancel', weight: 4, path: (i) => `/api/appointments/${1001 + ((i * 17) % 10000)}/cancel`, body: () => ({}) },
  { name: 'summary', weight: 2, path: () => '/api/summary?from=2026-11-18&to=2027-01-01' },
];
const slots = operations.find((operation) => operation.name === 'slots');

function mixedOperation(iteration) {
  // Each block of 100 iterations visits all 100 weight positions once.
  let position = (37 * iteration) % 100;
  for (const operation of operations) {
    if (position < operation.weight) return operation;
    position -= operation.weight;
  }
  throw new Error('Operation weights must sum to 100.');
}

export function setup() {
  const user = __ENV.APP_USER || 'demo';
  const password = __ENV.APP_PASSWORD || 'demo';
  const authorization = `Basic ${b64encode(`${user}:${password}`)}`;
  const reply = http.get(`${base}/api/services`, {
    headers: { Authorization: authorization }, tags: { phase: 'setup' },
  });
  if (reply.status !== 200) throw new Error(`Authentication check returned HTTP ${reply.status}`);
  return authorization;
}

function accepted(response, operation) {
  if (operation !== 'book') return response.status === 200;
  if (response.status === 201) return true;
  if (response.status !== 409) return false;
  const reason = response.json('error');
  return reason === 'Слот пересекается с существующей записью' || reason === 'Слот слишком короткий';
}

export default function (authorization) {
  const iteration = exec.scenario.iterationInTest;
  const operation = mode === 'heavy' ? slots : mixedOperation(iteration);
  const body = operation.body ? JSON.stringify(operation.body(iteration)) : null;
  const params = {
    headers: { Authorization: authorization, 'Content-Type': 'application/json' },
    tags: { phase: 'load', operation: operation.name },
    responseCallback: operation.name === 'book' ? bookingCodes : successCodes,
    redirects: 0,
    timeout: '25s',
  };
  const start = Date.now();
  const response = http.request(body === null ? 'GET' : 'POST', `${base}${operation.path(iteration)}`, body, params);
  const elapsed = Date.now() - start;
  let valid = false;
  try {
    valid = accepted(response, operation.name);
  } catch (_) {
    // A malformed error body is not an expected business rejection.
  }
  const tags = { operation: operation.name, code: String(response.status), result: valid ? 'expected' : 'unexpected' };
  clientTime.add(elapsed, tags);
  unexpected.add(!valid, tags);
  check(response, { 'ответ соответствует контракту': () => valid }, tags);
  if (!valid) console.warn(`operation=${operation.name} status=${response.status} error=${response.error || response.body}`);
  for (const [metric, header] of [[serverTime, 'X-Response-Time-Ms'], [sqlTime, 'X-Db-Time-Ms']]) {
    const value = response.headers[header];
    if (value !== undefined) metric.add(Number(value), tags);
  }
}

export function handleSummary(data) {
  const metrics = data.metrics;
  const time = metrics.client_time_ms.values;
  const errors = metrics.unexpected_responses.values;
  const dropped = metrics.dropped_iterations ? metrics.dropped_iterations.values.count : 0;
  const wallSeconds = data.state.testRunDurationMs / 1000;
  const summary = `${mode}: ${time.count} ответов, ${dropped} пропущено, ` +
    `p50=${time.med.toFixed(2)} мс, p95=${time['p(95)'].toFixed(2)} мс, ` +
    `max=${time.max.toFixed(2)} мс, ошибки=${(100 * errors.rate).toFixed(2)} %, ` +
    `получено ${ (time.count / wallSeconds).toFixed(2)} ответа/с за весь прогон\n`;
  const outputs = { stdout: summary };
  if (__ENV.RESULT) outputs[__ENV.RESULT] = JSON.stringify(data, null, 2);
  return outputs;
}
