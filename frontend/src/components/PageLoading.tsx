import { CloudOff } from 'lucide-react'

import { useBackendWarmup } from '@/hooks/useBackendWarmup'
import { EmptyState } from './EmptyState'
import { Loading } from './Loading'

/** Until a page has its data: loading, or waiting for a backend that sleeps or is gone. */
export function PageLoading({ label }: { label: string }) {
  const { status } = useBackendWarmup()
  if (status === 'unreachable')
    return (
      <EmptyState icon={CloudOff} title="The backend cannot be reached">
        Everything on this page comes from it. Try again with the button at the top. If that does
        not help, wait a few minutes.
      </EmptyState>
    )
  return <Loading label={status === 'ready' ? label : 'Waiting for the backend…'} />
}
