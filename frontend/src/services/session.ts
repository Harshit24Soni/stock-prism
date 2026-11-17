/**
 * Stock Prism Cryptographic Session Manager
 * Generates and persists a 256-bit (32-byte) cryptographically secure pseudorandom session token.
 */

const SESSION_STORAGE_KEY = 'stock_prism_session_token';
const HEX_64_REGEX = /^[0-9a-fA-F]{64}$/;

export function getOrCreateSessionToken(): string {
  try {
    let token = localStorage.getItem(SESSION_STORAGE_KEY);
    if (!token || !HEX_64_REGEX.test(token)) {
      const buffer = new Uint8Array(32);
      window.crypto.getRandomValues(buffer);
      token = Array.from(buffer, (b) => b.toString(16).padStart(2, '0')).join('');
      localStorage.setItem(SESSION_STORAGE_KEY, token);
    }
    return token;
  } catch (err) {
    console.warn('LocalStorage unavailable for session token. Generating ephemeral token.', err);
    const buffer = new Uint8Array(32);
    window.crypto.getRandomValues(buffer);
    return Array.from(buffer, (b) => b.toString(16).padStart(2, '0')).join('');
  }
}
