import { Camera, CameraResultType, CameraSource } from '@capacitor/camera'
import { Capacitor } from '@capacitor/core'

const MAX_WIDTH = 1024
const JPEG_QUALITY = 75

/** Returns a JPEG as base64 (no data: prefix), or null if the hero cancelled. */
export async function capturePhoto(): Promise<string | null> {
  if (Capacitor.isNativePlatform()) {
    try {
      const photo = await Camera.getPhoto({
        source: CameraSource.Prompt, // camera or gallery
        resultType: CameraResultType.Base64,
        width: MAX_WIDTH,
        quality: JPEG_QUALITY,
      })
      return photo.base64String ?? null
    } catch {
      return null // the hero closed the picker
    }
  }
  return pickInBrowser()
}

/** Browser fallback for development: file picker plus the same resize and JPEG quality. */
function pickInBrowser(): Promise<string | null> {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = 'image/*'
    input.onchange = async () => {
      const file = input.files?.[0]
      resolve(file ? await resizeToJpeg(file) : null)
    }
    input.oncancel = () => resolve(null)
    input.click()
  })
}

async function resizeToJpeg(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file)
  const scale = Math.min(1, MAX_WIDTH / bitmap.width)
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(bitmap.width * scale)
  canvas.height = Math.round(bitmap.height * scale)
  canvas.getContext('2d')!.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
  const url = canvas.toDataURL('image/jpeg', JPEG_QUALITY / 100)
  return url.slice(url.indexOf(',') + 1)
}
