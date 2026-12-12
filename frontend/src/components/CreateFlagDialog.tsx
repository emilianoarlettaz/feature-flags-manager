import Alert from '@mui/material/Alert'
import Button from '@mui/material/Button'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import { useActionState, useState } from 'react'
import { ApiError, createFlag } from '../api/client'
import type { Flag, FlagInput } from '../api/types'
import {
  DESCRIPTION_MAX_LENGTH,
  KEY_MAX_LENGTH,
  NAME_MAX_LENGTH,
  validateFlagKey,
} from '../validation'

type FieldErrors = Partial<Record<keyof FlagInput | 'form', string>>

interface CreateFlagDialogProps {
  open: boolean
  onClose: () => void
  onCreated: (flag: Flag) => void
}

const EMPTY: FlagInput = { key: '', name: '', description: '' }
const KEY_HINT = "Lowercase letters, numbers and hyphens. Can't be changed later."

function toFieldErrors(err: unknown): FieldErrors {
  if (!(err instanceof ApiError)) return { form: 'Something went wrong. Please try again.' }
  if (err.code === 'flag_already_exists') return { key: err.message }
  const fields = err.fieldErrors
  const known: FieldErrors = {}
  for (const field of ['key', 'name', 'description'] as const) {
    if (fields[field]) known[field] = fields[field]
  }
  return Object.keys(known).length > 0 ? known : { form: err.message }
}

export function CreateFlagDialog({ open, onClose, onCreated }: CreateFlagDialogProps) {
  const [values, setValues] = useState<FlagInput>(EMPTY)

  const [errors, submit, isPending] = useActionState<FieldErrors>(async () => {
    const input = { ...values, key: values.key.trim(), name: values.name.trim() }
    const clientErrors: FieldErrors = {}
    const keyError = validateFlagKey(input.key)
    if (keyError) clientErrors.key = keyError
    if (!input.name) clientErrors.name = 'Name is required.'
    if (Object.keys(clientErrors).length > 0) return clientErrors

    try {
      const flag = await createFlag(input)
      setValues(EMPTY)
      onCreated(flag)
      return {}
    } catch (err) {
      return toFieldErrors(err)
    }
  }, {})

  const update = (field: keyof FlagInput) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setValues((current) => ({ ...current, [field]: event.target.value }))

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm" aria-labelledby="new-flag-title">
      <form action={submit} noValidate>
        <DialogTitle id="new-flag-title">New flag</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            {errors.form && <Alert severity="error">{errors.form}</Alert>}
            <TextField
              label="Key"
              value={values.key}
              onChange={update('key')}
              error={Boolean(errors.key)}
              helperText={errors.key ?? KEY_HINT}
              required
              autoFocus
              autoComplete="off"
              slotProps={{ htmlInput: { maxLength: KEY_MAX_LENGTH, spellCheck: false } }}
            />
            <TextField
              label="Name"
              value={values.name}
              onChange={update('name')}
              error={Boolean(errors.name)}
              helperText={errors.name}
              required
              slotProps={{ htmlInput: { maxLength: NAME_MAX_LENGTH } }}
            />
            <TextField
              label="Description"
              value={values.description}
              onChange={update('description')}
              error={Boolean(errors.description)}
              helperText={
                errors.description ?? `${values.description.length}/${DESCRIPTION_MAX_LENGTH}`
              }
              multiline
              minRows={2}
              slotProps={{ htmlInput: { maxLength: DESCRIPTION_MAX_LENGTH } }}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="contained" loading={isPending}>
            Create flag
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  )
}
