const localHost = location.hostname === 'localhost' || location.hostname === '127.0.0.1';
const BASE = (import.meta.env.VITE_API_URL || (localHost ? 'http://127.0.0.1:5001' : 'https://campusconnect-bw9v.onrender.com')).replace(/\/$/, '');

async function request(path, options = {}) {
  const response = await fetch(BASE + path, { ...options, headers: { 'Content-Type': 'application/json', ...(options.headers || {}) } });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || body.message || ('Request failed (' + response.status + ')'));
  return body;
}
const json = (method, body) => ({ method, body: JSON.stringify(body) });
export const api = {
  events: () => request('/api/events'), users: () => request('/api/users'),
  registrations: id => request('/api/me/registrations?user_id=' + encodeURIComponent(id)),
  attendees: (id, organizer) => request('/api/events/' + encodeURIComponent(id) + '/registrations?organizer_id=' + encodeURIComponent(organizer)),
  register: (user_id, event_id) => request('/api/registrations', json('POST', {user_id, event_id})),
  deregister: (user_id, event_id) => request('/api/registrations/' + encodeURIComponent(event_id) + '?user_id=' + encodeURIComponent(user_id), {method:'DELETE'}),
  createEvent: data => request('/api/events', json('POST', data)),
  updateEvent: (id, data) => request('/api/events/' + encodeURIComponent(id), json('PATCH', data)),
  closeEvent: (id, organizer_id) => request('/api/events/' + encodeURIComponent(id) + '/close', json('POST', {organizer_id})),
  deleteEvent: (id, organizer_id) => request('/api/events/' + encodeURIComponent(id) + '?organizer_id=' + encodeURIComponent(organizer_id), {method:'DELETE'}),
};
export { BASE };
