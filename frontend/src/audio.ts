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
