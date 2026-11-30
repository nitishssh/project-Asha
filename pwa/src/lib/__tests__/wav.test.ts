import { describe, expect, it } from "vitest";
import { encodeWav } from "../wav";

describe("encodeWav", () => {
  it("writes the LINEAR16 16 kHz mono header the backend validates", () => {
    const wav = new DataView(encodeWav(new Float32Array(16_000)));
    const ascii = (offset: number) =>
      String.fromCharCode(...[0, 1, 2, 3].map((i) => wav.getUint8(offset + i)));

    expect(wav.byteLength).toBe(44 + 32_000);
    expect(ascii(0)).toBe("RIFF");
    expect(wav.getUint32(4, true)).toBe(36 + 32_000);
    expect(ascii(8)).toBe("WAVE");
    expect(ascii(12)).toBe("fmt ");
    expect(wav.getUint16(20, true)).toBe(1); // PCM
    expect(wav.getUint16(22, true)).toBe(1); // mono
    expect(wav.getUint32(24, true)).toBe(16_000);
    expect(wav.getUint32(28, true)).toBe(32_000); // byte rate
    expect(wav.getUint16(34, true)).toBe(16);
    expect(ascii(36)).toBe("data");
    expect(wav.getUint32(40, true)).toBe(32_000);
  });

  it("clamps and scales samples to 16-bit integers", () => {
    const wav = new DataView(encodeWav(new Float32Array([0, 1, -1, 2, -2, 0.5])));
    const samples = [0, 1, 2, 3, 4, 5].map((i) => wav.getInt16(44 + i * 2, true));

    expect(samples).toEqual([0, 32767, -32768, 32767, -32768, 16383]);
  });
});
