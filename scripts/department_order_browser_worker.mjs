/* Execute the exact synthetic WorkOrders runtime in this page's worker. */
let runtime;
let queue = Promise.resolve();
const JOURNAL_PREFIX = 'gzip:';

function localUrl(path) {
  const url = new URL(path);
  if (url.origin !== self.location.origin) throw new Error('Public order assets must share the page origin');
  return url;
}

async function loadArchive(config) {
  const response = await fetch(localUrl(config.archive_url));
  if (!response.ok) throw new Error('Public order runtime could not be loaded');
  const bytes = await response.arrayBuffer();
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  const digest = Array.from(hash, value => value.toString(16).padStart(2, '0')).join('');
  if (digest !== config.archive_sha256) throw new Error('Public order archive differs from its build manifest');
  return bytes;
}

async function packJournal(database) {
  if (typeof CompressionStream !== 'function') return database;
  const compressed = new Blob([database]).stream().pipeThrough(new CompressionStream('gzip'));
  const bytes = new Uint8Array(await new Response(compressed).arrayBuffer());
  let binary = '';
  for (let offset=0; offset<bytes.length; offset+=16384) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset+16384));
  }
  return JOURNAL_PREFIX + btoa(binary);
}

async function unpackJournal(database) {
  if (!database.startsWith(JOURNAL_PREFIX)) return database;
  const bytes = Uint8Array.from(atob(database.slice(JOURNAL_PREFIX.length)), character => character.charCodeAt(0));
  const restored = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
  return new Response(restored).text();
}

async function initialize(config, database) {
  if (runtime) throw new Error('Public order runtime already initialized');
  if (!config || typeof config.profile !== 'string' || typeof config.profile_sha256 !== 'string' ||
      !/^[a-f0-9]{64}$/.test(config.archive_sha256) ||
      config.sources?.[config.profile] !== config.profile_sha256) {
    throw new Error('Invalid public order runtime configuration');
  }
  const loader = localUrl(config.python_url);
  const [{loadPyodide}, archive] = await Promise.all([import(loader.href), loadArchive(config)]);
  const pyodide = await loadPyodide({indexURL: new URL('.', loader).href});
  pyodide.unpackArchive(archive, 'zip', {extractDir:'/department-orders'});
  await pyodide.runPythonAsync("import sys\nsys.path.insert(0, '/department-orders/scripts')");
  const candidate = pyodide.pyimport('department_order_browser');
  const inputs = [config.profile, config.profile_sha256];
  if (typeof database === 'string') inputs.push(await unpackJournal(database));
  const answer = JSON.parse(candidate.initialize(...inputs));
  runtime = candidate;
  return answer;
}

async function handle(message) {
  if (message.operation === 'init') return initialize(message.config, message.database);
  if (!runtime) throw new Error('Public order runtime is starting');
  if (!['read', 'request', 'advance', 'read_station', 'advance_station'].includes(message.operation)) {
    throw new Error('Unknown public order operation');
  }
  return JSON.parse(runtime.handle(message.operation, message.department_id, JSON.stringify(message.arguments ?? {})));
}

self.onmessage = ({data}) => {
  queue = queue.then(async () => {
    try {
      const reply = await handle(data);
      if (typeof reply.database === 'string') reply.database = await packJournal(reply.database);
      self.postMessage({id: data.id, ...reply});
    } catch (error) {
      self.postMessage({id: data.id, error: error.message?.trim().split('\n').at(-1) || 'Public order runtime unavailable'});
    }
  });
};
