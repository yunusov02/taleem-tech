import { decodeQR } from 'qr/decode.js';
import { useEffect, useRef } from 'react';
import { t } from '@/i18n';

const WIDTH = 480; // more pixels make it slower, not better
const PAUSE = 250;
const SAME = 5000; // the card is still in front of the camera

/** Reads the QR codes that are held before the camera. */
export function Camera({
  onRead,
  onFail,
}: {
  onRead: (text: string) => void;
  onFail: () => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const callbacks = useRef({ onRead, onFail });
  useEffect(() => {
    callbacks.current = { onRead, onFail };
  });

  useEffect(() => {
    let stream: MediaStream | undefined;
    let timer: ReturnType<typeof setTimeout>;
    let isOver = false;
    let last = { text: '', at: 0 };
    const canvas = document.createElement('canvas');
    const pen = canvas.getContext('2d', { willReadFrequently: true });

    function look() {
      const player = video.current;
      if (player?.videoWidth && pen) {
        canvas.width = WIDTH;
        canvas.height = Math.round((WIDTH * player.videoHeight) / player.videoWidth);
        pen.drawImage(player, 0, 0, canvas.width, canvas.height);
        try {
          const text = decodeQR(pen.getImageData(0, 0, canvas.width, canvas.height));
          if (text !== last.text || Date.now() - last.at > SAME) callbacks.current.onRead(text);
          last = { text, at: Date.now() };
        } catch {
          // There is no code in this picture.
        }
      }
      timer = setTimeout(look, PAUSE);
    }

    async function start() {
      try {
        // The front camera: a tablet at the entrance looks at whoever comes.
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } });
        if (isOver) return stop();
        if (video.current) {
          video.current.srcObject = stream;
          await video.current.play();
        }
        look();
      } catch {
        if (!isOver) callbacks.current.onFail();
      }
    }

    function stop() {
      isOver = true;
      clearTimeout(timer);
      stream?.getTracks().forEach((track) => track.stop());
    }

    void start();
    return stop;
  }, []);

  return <video ref={video} className="door__video" aria-label={t('door.camera')} muted playsInline />;
}
