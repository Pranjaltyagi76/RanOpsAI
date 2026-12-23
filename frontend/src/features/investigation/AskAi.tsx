import { useQuery } from '@tanstack/react-query'
import { LoaderCircle, Sparkles } from 'lucide-react'

import { ErrorState } from '@/components/ErrorState'
import { Button } from '@/components/ui/button'
import { useAiEnabled } from '@/hooks/useBackendWarmup'
import { aiStatusQuery, useInvestigate } from './queries'

/** Lets an AI choose which explanations to test. Shows nothing if the server has no AI. */
export function AskAi({ incidentId }: { incidentId: string }) {
  const enabled = useAiEnabled()
  const status = useQuery({ ...aiStatusQuery, enabled })
  const investigate = useInvestigate(incidentId)
  if (!enabled || !status.data?.enabled) return null

  const left = status.data.remaining_today
  return (
    <div className="space-y-4 border-t pt-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <p className="max-w-2xl text-sm text-muted-foreground">
          An AI can pick the explanations to test instead. The same fixed rules then check them, so
          it cannot make up evidence. It takes up to half a minute.{' '}
          {left > 0
            ? `${left} of ${status.data.daily_cap} AI requests are left today, for all visitors together.`
            : 'Today’s AI requests are used up. The rules work as usual.'}
        </p>
        <Button
          variant="outline"
          disabled={investigate.isPending || left === 0}
          onClick={() => investigate.mutate('llm')}
        >
          {investigate.isPending ? (
            <LoaderCircle className="animate-spin" aria-hidden />
          ) : (
            <Sparkles aria-hidden />
          )}
          {investigate.isPending ? 'Asking the AI…' : 'Investigate with AI'}
        </Button>
      </div>
      {investigate.isError && <ErrorState error={investigate.error} />}
    </div>
  )
}
