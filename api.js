// Connects index.html to the Flask backend. Change this to your Render URL.
const API_URL = 'https://optimeal-9tgj.onrender.com';
let authToken = '';

async function call(path, method = 'GET', data) {
  try {
    const res = await fetch(API_URL + '/api/v1' + path, {
      method,
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + authToken },
      body: data ? JSON.stringify(data) : undefined
    });
    const out = await res.json();
    if (out.error) app.showToast(out.error, 'error');
    return out;
  } catch (e) {
    app.showToast('Server not reachable. Wait a minute and try again.', 'error');
    return { ok: false };
  }
}

async function sync() {
  if (!authToken) return;
  const d = await call('/sync');
  if (!d.ok) return;
  d.rescueOffers.forEach(o => // server controls the price, not the browser timer
    Object.defineProperty(o, 'currentDiscount', { value: o.currentDiscount, writable: false, enumerable: true }));
  ['meals', 'intentions', 'reservations', 'rescueOffers', 'claimedTokens', 'verificationLogs']
    .forEach(k => MOCK_DATA[k] = d[k]);
  MOCK_DATA.demandTelemetry = Object.freeze(d.demandTelemetry);
  MOCK_DATA[d.user.role + 'Notifications'] = d.notifications;
  if (!app.state.user) return;
  Object.assign(app.state.user, d.user);
  const counters = document.querySelectorAll('#view-student-home [data-counter]');
  ['mealsReserved', 'rescueClaimed', 'moneySaved', 'foodSavedKg'].forEach((k, i) => {
    counters[i].setAttribute('data-counter', d.user[k]);
    counters[i].textContent = Math.round(d.user[k] * 10) / 10;
  });
  app.renderNavigation();
  app.refreshAllRoleViews();
}

async function signIn(path, data) {
  const out = await call(path, 'POST', data);
  if (out.ok) { authToken = out.token; await sync(); }
  return out;
}
const act = async (path, method, data) => { const out = await call(path, method, data); await sync(); return out; };

Object.assign(api, {
  login: (emailOrId, password, role) => signIn('/auth/login', { emailOrId, password, role }),
  register: data => signIn('/auth/register', data),
  getMeals: async () => MOCK_DATA.meals,
  submitIntention: (id, status) => act('/intentions/' + id, 'PUT', { status }),
  processPayment: d => call('/payments', 'POST', { ...d, methodLabel: PAY_METHODS.find(m => m.id === d.method).label }),
  reserveMeal: (mealId, payment) => act('/reservations', 'POST', { mealId, payment }),
  claimRescue: (id, payment) => act(`/rescue/${id}/claim`, 'POST', { payment }),
  publishRescue: data => act('/rescue', 'POST', data),
  verifyToken: tokenId => act('/tokens/verify', 'POST', { tokenId }),
  askInsights: async prompt => {
    const out = await call('/insights/ask', 'POST', { prompt });
    return { reply: out.reply || 'No answer available.' };
  }
});

const localLogout = app.logout.bind(app);
Object.assign(app, {
  logout() { authToken = ''; localLogout(); },
  adminMarkOfferSoldOut: id => act('/rescue/' + id, 'PATCH'),
  adminRemoveOffer: id => act('/rescue/' + id, 'DELETE'),
  markSingleNotifRead: id => act('/notifications/read', 'POST', { id }),
  markAllNotifsRead: () => act('/notifications/read', 'POST', {}),
  clearAllNotifs: () => act('/notifications/clear', 'POST', {})
});

setInterval(sync, 30000);
