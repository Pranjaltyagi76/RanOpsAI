import { CircleHelp } from 'lucide-react'
import { useNavigate } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { useStartSimulation } from './queries'

export function MysteryCard() {
  const navigate = useNavigate()
  const start = useStartSimulation()
  return (
    <Card className="max-w-xl lg:max-w-sm">
      <CardHeader>
        <CardTitle className="text-base">Mystery incident</CardTitle>
        <CardDescription>
          The server secretly picks what goes wrong, where, and how badly. It may also be nothing.
          Find the cause, then reveal the answer and see how close you got.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <Button
          variant="outline"
          disabled={start.isPending}
          onClick={() =>
            start.mutate(
              { mystery: true },
              { onSuccess: (run) => void navigate(`/simulations/${run.id}`) },
            )
          }
        >
          <CircleHelp aria-hidden />
          {start.isPending ? 'Starting…' : 'Start a mystery'}
        </Button>
        {start.isError && <ErrorState error={start.error} />}
      </CardContent>
    </Card>
  )
}
