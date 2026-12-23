import { RotateCw, TriangleAlert } from 'lucide-react'
import { Link, useRouteError } from 'react-router'

import { EmptyState } from '@/components/EmptyState'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'

/** A page that crashed, or whose code could not be loaded, for example after a new release. */
export function RouteError() {
  const error = useRouteError()
  console.error(error)
  return (
    <>
      <PageHeader
        title="Something went wrong"
        description="This page could not be shown. The rest of the app still works."
      />
      <EmptyState
        icon={TriangleAlert}
        title="Reload to try again"
        action={
          <div className="flex flex-wrap justify-center gap-2">
            <Button onClick={() => window.location.reload()}>
              <RotateCw aria-hidden />
              Reload
            </Button>
            <Button asChild variant="outline">
              <Link to="/">Go to the dashboard</Link>
            </Button>
          </div>
        }
      >
        A new version may have been published since you opened the app, or the connection was
        interrupted.
      </EmptyState>
    </>
  )
}
