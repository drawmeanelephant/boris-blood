// Decode directly into bytes when supported. Keep atob's forgiving input
// rules and runtime-specific error messages for the pinned HTTP handler.
export function decodeBase64(value) {
  if (typeof Uint8Array.fromBase64 === "function") {
    try {
      return Uint8Array.fromBase64(value);
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
    }
  }
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < bytes.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}
