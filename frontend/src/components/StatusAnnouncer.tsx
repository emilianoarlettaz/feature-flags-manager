import Alert, { type AlertColor } from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Snackbar from '@mui/material/Snackbar'
import { visuallyHidden } from '@mui/utils'

interface StatusAnnouncerProps {
  message: string | null
  severity: AlertColor
  onClose: () => void
}

/**
 * Announces outcomes (toggle failures, created flags) to everyone:
 * - a visually hidden live region that is always mounted, so screen readers reliably announce
 *   each new message (regions inserted together with their text are often skipped);
 * - a visible toast for sighted users, which is not itself a live region (no double reading).
 */
export function StatusAnnouncer({ message, severity, onClose }: StatusAnnouncerProps) {
  return (
    <>
      <Box role="status" aria-live="polite" aria-atomic="true" sx={visuallyHidden}>
        {message ?? ''}
      </Box>
      <Snackbar
        open={message !== null}
        autoHideDuration={6000}
        onClose={(_, reason) => reason !== 'clickaway' && onClose()}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert
          role="none"
          severity={severity}
          variant="filled"
          onClose={onClose}
          sx={{ width: '100%' }}
        >
          {message}
        </Alert>
      </Snackbar>
    </>
  )
}
