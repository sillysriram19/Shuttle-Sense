const CONSENT_KEY = 'shuttle_sense_cookie_consent';

function getConsent() {
  try {
    return localStorage.getItem(CONSENT_KEY);
  } catch {
    return null;
  }
}

function setConsent(value) {
  try {
    localStorage.setItem(CONSENT_KEY, value);
  } catch {
    // Ignore storage quota or private-mode errors.
  }
}

function removeBanner() {
  document.getElementById('cookie-consent-banner')?.remove();
}

function showCookieBanner() {
  removeBanner();
  const banner = document.createElement('aside');
  banner.id = 'cookie-consent-banner';
  banner.className = 'cookie-banner';
  banner.setAttribute('role', 'dialog');
  banner.setAttribute('aria-label', 'Cookie consent');
  banner.innerHTML = `
    <div class="cookie-banner-copy">
      <strong>Cookies &amp; local preferences</strong>
      <p>Shuttle Sense uses only essential cookies for sign-in and security, plus optional local storage for your theme choice. No advertising or tracking cookies are used. <a href="cookies.html">Cookie Policy</a> · <a href="privacy.html">Privacy Policy</a></p>
    </div>
    <div class="cookie-banner-actions">
      <button type="button" class="outline" data-consent="essential">Essential only</button>
      <button type="button" class="outline" data-consent="preferences">Accept preferences</button>
    </div>
  `;
  banner.querySelectorAll('[data-consent]').forEach(btn => {
    btn.addEventListener('click', () => {
      setConsent(btn.dataset.consent);
      removeBanner();
    });
  });
  document.body.appendChild(banner);
}

if (!getConsent()) {
  showCookieBanner();
}

document.addEventListener('click', event => {
  const trigger = event.target.closest?.('[data-cookie-settings]');
  if (trigger) {
    showCookieBanner();
  }
});
