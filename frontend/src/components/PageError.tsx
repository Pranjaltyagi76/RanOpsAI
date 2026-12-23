import { ArrowLeft, SearchX } from 'lucide-react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { ApiError } from '@/lib/api'
import { EmptyState } from './EmptyState'
import { ErrorState } from './ErrorState'
import { PageHeader } from './PageHeader'

/** A detail page that could not be loaded. What does not exist is not worth another try. */
export function PageError({
  error,
  onRetry,
  back,
}: {
  error: Error
  onRetry: () => void
  back: { to: string; label: string }
}) {
  const link = (
    <Button asChild size="sm" variant="outline">
      <Link to={back.to}>
        <ArrowLeft aria-hidden />
        {back.label}
      </Link>
    </Button>
  )
  // 422: the address does not even contain a valid id.
  if (error instanceof ApiError && (error.status === 404 || error.status === 422))
    return (
      <>
        <PageHeader title="Not found" description="There is nothing at this address." />
        <EmptyState icon={SearchX} title="It may have expired" action={link}>
          Simulations and their incidents are deleted after a day.
        </EmptyState>
      </>
    )
  return (
    <>
      <PageHeader title="Could not load this page" description="Your data is not affected." />
      <div className="space-y-4">
        <ErrorState error={error} onRetry={onRetry} />
        {link}
      </div>
    </>
  )
}
