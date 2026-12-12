import Paper from '@mui/material/Paper'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import Typography from '@mui/material/Typography'
import type { Environment, Flag } from '../api/types'
import { FlagToggle } from './FlagToggle'

interface FlagTableProps {
  flags: Flag[]
  environments: Environment[]
  onFlagUpdated: (flag: Flag) => void
  onError: (message: string) => void
}

export function FlagTable({ flags, environments, onFlagUpdated, onError }: FlagTableProps) {
  return (
    <TableContainer component={Paper} variant="outlined">
      <Table aria-label="Feature flags">
        <TableHead>
          <TableRow>
            <TableCell scope="col">Flag</TableCell>
            <TableCell scope="col">Description</TableCell>
            {environments.map((env) => (
              <TableCell key={env.key} scope="col" align="center">
                {env.name}
              </TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {flags.map((flag) => (
            <TableRow key={flag.key} hover>
              <TableCell component="th" scope="row">
                <Typography variant="body2" sx={{ fontWeight: 600 }}>
                  {flag.name}
                </Typography>
                <Typography variant="body2" sx={{ color: 'text.secondary', fontFamily: 'monospace' }}>
                  {flag.key}
                </Typography>
              </TableCell>
              <TableCell>
                {/* Rendered as plain text: React escapes it, no HTML/Markdown interpretation. */}
                <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                  {flag.description || '—'}
                </Typography>
              </TableCell>
              {environments.map((env) => (
                <TableCell key={env.key} align="center">
                  <FlagToggle
                    flag={flag}
                    environment={env}
                    onUpdated={onFlagUpdated}
                    onError={onError}
                  />
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  )
}
