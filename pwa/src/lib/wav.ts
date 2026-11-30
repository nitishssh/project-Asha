/** Push-to-talk audio as the backend expects it: LINEAR16, 16 kHz, mono WAV. */

export const TARGET_SAMPLE_RATE = 16_000;
/** Google's synchronous recognize stops at 60s; stay safely below it. */
export const MAX_RECORDING_SECONDS = 55;

/** Encode mono float samples (-1..1) as a 16-bit PCM WAV file. */
export function encodeWav(samples: Float32Array, sampleRate = TARGET_SAMPLE_RATE): ArrayBuffer {
  const dataBytes = samples.length * 2;
  const buffer = new ArrayBuffer(44 + dataBytes);
  const view = new DataView(buffer);
  const ascii = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i += 1) view.setUint8(offset + i, text.charCodeAt(i));
  };

  ascii(0, "RIFF");
  view.setUint32(4, 36 + dataBytes, true);
  ascii(8, "WAVE");
  ascii(12, "fmt ");
  view.setUint32(16, 16, true); // fmt chunk size
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // byte rate
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  ascii(36, "data");
  view.setUint32(40, dataBytes, true);

  for (let i = 0; i < samples.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
  }
  return buffer;
}

/**
 * Convert a browser recording (webm/ogg/mp4) to a 16 kHz mono WAV blob.
 * Decoding and resampling use the Web Audio API, so this runs in the browser only.
 */
export async function recordingToWav(recording: Blob): Promise<Blob> {
  const decodeContext = new AudioContext();
  try {
    const decoded = await decodeContext.decodeAudioData(await recording.arrayBuffer());
    const seconds = Math.min(decoded.duration, MAX_RECORDING_SECONDS);
    const frames = Math.max(1, Math.ceil(seconds * TARGET_SAMPLE_RATE));
    // A one-channel offline context downmixes and resamples in one pass.
    const offline = new OfflineAudioContext(1, frames, TARGET_SAMPLE_RATE);
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start();
    const rendered = await offline.startRendering();
    return new Blob([encodeWav(rendered.getChannelData(0))], { type: "audio/wav" });
  } finally {
    void decodeContext.close();
  }
}
