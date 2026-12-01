// What the page tests share: clips of mp3 frames as the voices send them, and base64.
export const SONIOX = [0xFF, 0xF3, 0xC4, 0xC4];   // MPEG-2 Layer III, 128 kb/s, 24 kHz, mono, no CRC
export const ELEVEN = [0xFF, 0xFA, 0x92, 0x64];   // MPEG-1 Layer III, 128 kb/s, 44.1 kHz, padded, with CRC

/** A clip's opening bytes: an ID3 tag (if asked) and `frames` frames of junk audio. */
export function mp3(header, frames=3, id3=true){
  const ver=(header[1]>>3)&3;
  const [samples,rate]=ver===3?[1152,44100]:[576,24000];
  const length=Math.floor(Math.floor(samples/8)*128*1000/rate)+((header[2]>>1)&1);
  const tag=id3?[...Buffer.from('ID3\x04\x00\x00\x00\x00\x00\x0a','latin1'),...Buffer.from('T'.repeat(10))]:[];
  const frame=[...header,...new Array(length-4).fill(0x55)];
  const out=[...tag]; for(let i=0;i<frames;i++) out.push(...frame);
  return out;
}
export const b64=bytes=>Buffer.from(Uint8Array.from(bytes)).toString('base64');
