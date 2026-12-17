export type Ringing = { stop: () => void };

// Seconds of sound and of silence, and the tones: a telephone, and what one hears in it.
const SOUNDS = {
  in: { tones: [480, 620], on: 1.2, every: 3, volume: 0.22 },
  out: { tones: [425], on: 1, every: 5, volume: 0.07 },
};

/** Without a file. A browser is silent in a tab where nothing has been pressed yet. */
export function ring(kind: keyof typeof SOUNDS): Ringing {
  const { tones, on, every, volume } = SOUNDS[kind];
  const context = new AudioContext();
  const gain = context.createGain();
  gain.gain.value = 0;
  gain.connect(context.destination);
  for (const frequency of tones) {
    const tone = context.createOscillator();
    tone.frequency.value = frequency;
    tone.connect(gain);
    tone.start();
  }
  const once = () => {
    const now = context.currentTime;
    gain.gain.setTargetAtTime(volume, now, 0.02);
    gain.gain.setTargetAtTime(0, now + on, 0.04);
  };
  once();
  const timer = setInterval(once, every * 1000);
  let isOver = false;
  return {
    stop() {
      if (isOver) return;
      isOver = true;
      clearInterval(timer);
      void context.close();
    },
  };
}
