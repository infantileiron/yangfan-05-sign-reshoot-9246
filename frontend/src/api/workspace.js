import { request } from './client.js';

export const api = {
  signIn: data => request('/auth/login', { method: 'POST', body: data }),
  profile: () => request('/profile'),
  datasets: () => request('/datasets'),
  dataset: id => request('/datasets/' + id),
  upload: data => request('/datasets', { method: 'POST', body: data }),
  runs: () => request('/runs'),
  run: id => request('/runs/' + id),
  submit: data => request('/runs', { method: 'POST', body: data }),
  review: (id, data) => request('/runs/' + id + '/review', { method: 'POST', body: data }),
  reviews: () => request('/reviews'),
  audit: () => request('/audit'),
  cameras: () => request('/cameras'),
  saveCamera: (code, data) => request('/cameras/' + encodeURIComponent(code), { method: 'PUT', body: data }),
  calibrations: () => request('/calibrations'),
  calibration: id => request('/calibrations/' + id),
  publishCalibration: runId => request('/calibrations', { method: 'POST', body: { run_id: runId } }),
  registrations: (status = '') => request('/registrations' + (status ? '?status=' + status : '?include_basis=true')),
  registration: sampleId => request('/registrations/' + encodeURIComponent(sampleId)),
  release: (runId, samples) => request('/runs/' + runId + '/registrations', { method: 'POST', body: { samples } }),
  download: path => request(path, { download: true }),
};
