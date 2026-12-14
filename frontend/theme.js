const storageKey = 'shuttle-sense-theme';
let storedTheme;
try { storedTheme = localStorage.getItem(storageKey); } catch {}
const initialTheme = storedTheme === 'dark' || storedTheme === 'light'
  ? storedTheme
  : (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#101f1b' : '#166b4d');
  document.querySelectorAll('[data-theme-toggle]').forEach(button => {
    const next = theme === 'dark' ? 'light' : 'dark';
    button.setAttribute('aria-label', `Switch to ${next} mode`);
    button.setAttribute('title', `Switch to ${next} mode`);
    button.setAttribute('aria-pressed', String(theme === 'dark'));
    button.querySelector('.theme-icon').textContent = theme === 'dark' ? '☀' : '☾';
    button.querySelector('.theme-label').textContent = `${next[0].toUpperCase()}${next.slice(1)} mode`;
  });
}

applyTheme(initialTheme);
document.querySelectorAll('[data-theme-toggle]').forEach(button => button.addEventListener('click', () => {
  const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem(storageKey, theme); } catch {}
  applyTheme(theme);
}));
