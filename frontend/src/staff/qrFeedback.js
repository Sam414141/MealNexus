export const ATTENDANCE_RESULTS = {
  verified: [
    'Eligible & Attendance Verified',
    'Dine-in attendance recorded. No extra meal credit was deducted.',
  ],
  already_verified: [
    'Duplicate scan — already verified',
    'Attendance is already recorded for this booking. Do not serve twice or deduct another credit.',
  ],
  duplicate_scan: [
    'QR code already scanned',
    'This is the same QR code you just scanned. Ask the next customer to show their QR, or use manual verification.',
  ],
  cancelled: [
    'Cancelled booking',
    'This booking was skipped before the cutoff and is not eligible for dine-in service.',
  ],
  not_found: [
    'Booking not found',
    'Check the booking code, customer name/mobile, and meal date, then try again.',
  ],
  ineligible: [
    'Ineligible booking',
    'Only a charged, eligible dine-in meal for today can be verified.',
  ],
  invalid_qr: [
    'Expired or invalid QR code',
    'Attendance QR passes expire after 2 minutes. Ask the customer to refresh their QR in MealNexus, or use manual verification.',
  ],
  invalid_qr_format: [
    'Unrecognized QR code',
    'This code is not a MealNexus attendance QR. Ask the customer to open their MealNexus dashboard pass, or use manual verification.',
  ],
}

export const QR_TOKEN_PATTERN = /^MNQR-[A-Za-z0-9_-]{43}$/

export function classifyCameraError(err, isSecureContext = true) {
  const name = err?.name || ''
  if (!isSecureContext || name === 'SecurityError') {
    return {
      title: 'Secure connection required',
      detail: 'Camera scanning only works on HTTPS or localhost. Use an external QR scanner or manual verification instead.',
    }
  }
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
    return {
      title: 'Camera permission blocked',
      detail: 'Allow camera access in your browser site settings and tap Start camera again, or switch to manual verification.',
    }
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
    return {
      title: 'No camera detected',
      detail: 'Connect a camera to scan QR codes, or use an external QR scanner or manual verification.',
    }
  }
  if (name === 'NotReadableError' || name === 'TrackStartError') {
    return {
      title: 'Camera is busy',
      detail: 'Close any other app or browser tab using the camera and retry, or use manual verification.',
    }
  }
  return {
    title: 'Camera unavailable',
    detail: 'Camera scanning could not start on this device. Retry, or use an external QR scanner or manual verification.',
  }
}
