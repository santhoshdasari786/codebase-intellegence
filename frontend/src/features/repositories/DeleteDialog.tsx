import { ConfirmDialog } from '../../components/ConfirmDialog'

interface Props {
  name: string
  pending: boolean
  error: unknown
  onCancel: () => void
  onConfirm: () => void
}

export function DeleteDialog({ name, ...props }: Props) {
  return (
    <ConfirmDialog title={`Delete ${name}?`} confirmLabel="Delete repository" {...props}>
      Its files, search data and conversations are removed from this computer. Data already sent to
      outside services cannot be recalled.
    </ConfirmDialog>
  )
}
