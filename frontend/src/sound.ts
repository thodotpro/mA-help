let context: AudioContext | undefined

/** Short two-note chime. Browsers only allow audio after a tap, so it fails quietly before that. */
export function playChime(): void {
  try {
    context ??= new AudioContext()
    if (context.state === 'suspended') void context.resume()
    const start = context.currentTime
    ;[880, 1320].forEach((frequency, i) => {
      const oscillator = context!.createOscillator()
      const gain = context!.createGain()
      oscillator.frequency.value = frequency
      gain.gain.setValueAtTime(0.0001, start + i * 0.15)
      gain.gain.exponentialRampToValueAtTime(0.12, start + i * 0.15 + 0.02)
      gain.gain.exponentialRampToValueAtTime(0.0001, start + i * 0.15 + 0.4)
      oscillator.connect(gain).connect(context!.destination)
      oscillator.start(start + i * 0.15)
      oscillator.stop(start + i * 0.15 + 0.45)
    })
  } catch {
    // No audio available; the board still works.
  }
}
