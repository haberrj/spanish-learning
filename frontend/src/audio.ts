// Normalize MediaRecorder output before upload. The original blob stays on the device.
export async function recording(blob: Blob) {
  const ctx = new AudioContext();
  try {
    const source = await ctx.decodeAudioData(await blob.arrayBuffer());
    const offline = new OfflineAudioContext(
      1,
      Math.ceil(source.duration * 16000),
      16000,
    );
    const node = offline.createBufferSource();
    node.buffer = source;
    node.connect(offline.destination);
    node.start();
    const samples = (await offline.startRendering()).getChannelData(0);
    const out = new DataView(new ArrayBuffer(44 + samples.length * 2));
    const put = (offset: number, s: string) =>
      [...s].forEach((v, i) => out.setUint8(offset + i, v.charCodeAt(0)));
    put(0, "RIFF");
    out.setUint32(4, out.byteLength - 8, true);
    put(8, "WAVEfmt ");
    out.setUint32(16, 16, true);
    out.setUint16(20, 1, true);
    out.setUint16(22, 1, true);
    out.setUint32(24, 16000, true);
    out.setUint32(28, 32000, true);
    out.setUint16(32, 2, true);
    out.setUint16(34, 16, true);
    put(36, "data");
    out.setUint32(40, samples.length * 2, true);
    samples.forEach((v, i) =>
      out.setInt16(44 + 2 * i, Math.min(1, Math.max(-1, v)) * 32767, true),
    );
    return new Blob([out], { type: "audio/wav" });
  } finally {
    await ctx.close();
  }
}

export function micProblem(reason: unknown) {
  const name = typeof reason === "string" ? reason : (reason as Error)?.name;
  switch (name) {
    case "NotAllowedError":
    case "PermissionDeniedError":
    case "SecurityError":
    case "not-allowed":
      return "Microphone access is blocked. In Chrome, open the site controls beside the address, set Microphone to Allow and reload. Also check your operating system’s microphone permission for Chrome.";
    case "NotFoundError":
    case "DevicesNotFoundError":
    case "audio-capture":
      return "No microphone was found. Connect a microphone and choose it as the browser’s input.";
    case "NotReadableError":
    case "TrackStartError":
      return "The microphone is busy or unavailable. Close other recording apps and try again.";
    case "no-speech":
      return "No speech detected. Check your input level in Settings, then speak again.";
    case "network":
    case "service-not-allowed":
      return "The browser’s speech service is unavailable. Check your connection or configure a transcription provider in Admin.";
    case "language-not-supported":
      return "This browser cannot recognize the selected variety. Choose another variety in Settings or configure transcription.";
    default:
      return reason instanceof Error
        ? reason.message
        : "Speech recognition stopped. Try again.";
  }
}

export function openMicrophone() {
  if (!window.isSecureContext)
    throw Error(
      "Open Rumbo over HTTPS or on localhost to use your microphone.",
    );
  if (!navigator.mediaDevices?.getUserMedia)
    throw Error(
      "Microphone access is unavailable in this browser. Open the site directly in a modern browser.",
    );
  // Ask the browser inside the user gesture, before any requests to the API.
  return navigator.mediaDevices.getUserMedia({ audio: true });
}

export function release(stream?: MediaStream) {
  stream?.getTracks().forEach((track) => track.stop());
}
