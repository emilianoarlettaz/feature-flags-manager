import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import CircularProgress from '@mui/material/CircularProgress'
import Container from '@mui/material/Container'
import Paper from '@mui/material/Paper'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { AlertColor } from '@mui/material/Alert'
import { useState } from 'react'
import type { Flag } from './api/types'
import { CreateFlagDialog } from './components/CreateFlagDialog'
import { FlagTable } from './components/FlagTable'
import { StatusAnnouncer } from './components/StatusAnnouncer'
import { useFlags } from './hooks/useFlags'

interface Notice {
  message: string
  severity: AlertColor
}

export default function App() {
  const { flags, environments, status, error, reload, replaceFlag, addFlag } = useFlags()
  const [notice, setNotice] = useState<Notice | null>(null)
  const [dialogOpen, setDialogOpen] = useState(false)
  // A new key per opening remounts the dialog, so it never shows a previous attempt's input.
  const [dialogSession, setDialogSession] = useState(0)
  const openDialog = () => {
    setDialogSession((session) => session + 1)
    setDialogOpen(true)
  }
  const showError = (message: string) => setNotice({ message, severity: 'error' })

  const handleCreated = (flag: Flag) => {
    addFlag(flag)
    setDialogOpen(false)
    setNotice({ message: `Flag ${flag.key} created.`, severity: 'success' })
  }

  return (
    <Container component="main" maxWidth="lg" sx={{ py: 4 }}>
      <Stack
        direction="row"
        sx={{ alignItems: 'center', justifyContent: 'space-between', mb: 3 }}
      >
        <Box>
          <Typography variant="h4" component="h1">
            Feature flags
          </Typography>
          <Typography sx={{ color: 'text.secondary' }}>
            Turn features on or off per environment.
          </Typography>
        </Box>
        <Button variant="contained" onClick={openDialog}>
          New flag
        </Button>
      </Stack>

      {status === 'loading' && (
        <Box sx={{ display: 'flex', justifyContent: 'center', py: 6 }}>
          <CircularProgress aria-label="Loading flags" />
        </Box>
      )}

      {status === 'error' && (
        <Alert
          severity="error"
          action={
            <Button color="inherit" size="small" onClick={() => void reload()}>
              Retry
            </Button>
          }
        >
          Could not load flags. {error?.message}
        </Alert>
      )}

      {status === 'ready' && flags.length === 0 && (
        <Paper variant="outlined" sx={{ p: 4, textAlign: 'center' }}>
          <Typography>No flags yet — create the first one.</Typography>
        </Paper>
      )}

      {status === 'ready' && flags.length > 0 && (
        <FlagTable
          flags={flags}
          environments={environments}
          onFlagUpdated={replaceFlag}
          onError={showError}
        />
      )}

      <CreateFlagDialog
        key={dialogSession}
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        onCreated={handleCreated}
      />

      <StatusAnnouncer
        message={notice?.message ?? null}
        severity={notice?.severity ?? 'info'}
        onClose={() => setNotice(null)}
      />
    </Container>
  )
}
