import Alert, { type AlertColor } from '@mui/material/Alert'
import Snackbar from '@mui/material/Snackbar'

interface StatusAnnouncerProps {
  message: string | null
  severity: AlertColor
  onClose: () => void
}

/** Visible toast that is also a polite live region, so screen readers announce outcomes. */
export function StatusAnnouncer({ message, severity, onClose }: StatusAnnouncerProps) {
  return (
    <Snackbar
      open={message !== null}
      autoHideDuration={6000}
      onClose={(_, reason) => reason !== 'clickaway' && onClose()}
      anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
    >
      <Alert
        role="status"
        aria-live="polite"
        severity={severity}
        variant="filled"
        onClose={onClose}
        sx={{ width: '100%' }}
      >
        {message}
      </Alert>
    </Snackbar>
  )
}
