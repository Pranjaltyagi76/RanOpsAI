import { ChevronRight, CircleCheck, CircleHelp, CircleX } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { Fact } from '@/components/Fact'
import { Card, CardContent } from '@/components/ui/card'
import {
  formatDateTime,
  formatNumber,
  formatShare,
  formatSimTime,
  readable,
} from '@/lib/format'
import type { CheckResult, Diagnosis, Hypothesis, Investigation } from '@/types/investigation'
import { AskAi } from './AskAi'

const HEAD_CLASS = 'py-2 pr-3 text-left font-medium whitespace-nowrap last:pr-0'
const CELL_CLASS = 'py-2 pr-3 whitespace-nowrap last:pr-0'

function ComponentLink({ componentKey }: { componentKey: string }) {
  return (
    <Link
      to={{ search: `?component=${componentKey}` }}
      replace
      preventScrollReset
      className="font-medium underline-offset-4 hover:underline"
      aria-label={`Show charts of ${componentKey}`}
      onClick={() => document.getElementById('telemetry')?.scrollIntoView({ behavior: 'smooth' })}
    >
      {componentKey}
    </Link>
  )
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="space-y-2">
      <h4 className="text-sm font-semibold">{title}</h4>
      {children}
    </div>
  )
}

function Check({ check }: { check: CheckResult }) {
  const Icon = check.satisfied ? CircleCheck : CircleX
  return (
    <li className="flex gap-2.5">
      <Icon
        className={`mt-0.5 size-4 shrink-0 ${check.satisfied ? 'text-success' : 'text-muted-foreground'}`}
        aria-hidden
      />
      <span>
        <span className="sr-only">{check.satisfied ? 'Met: ' : 'Not met: '}</span>
        {check.expects}.
        <span className="block text-muted-foreground">{check.detail}</span>
      </span>
    </li>
  )
}

function Explanation({ hypothesis, open }: { hypothesis: Hypothesis; open: boolean }) {
  const met = hypothesis.checks.filter((check) => check.satisfied).length
  return (
    <details open={open} className="group border-b last:border-0">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2.5 outline-none hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset [&::-webkit-details-marker]:hidden">
        <ChevronRight
          className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-90"
          aria-hidden
        />
        <span className="font-medium">
          {hypothesis.title}
          {hypothesis.root_component && ` on ${hypothesis.root_component}`}
        </span>
        <span className="ml-auto text-right text-muted-foreground tabular-nums">
          {met} of {hypothesis.checks.length} checks met
        </span>
      </summary>
      <ul className="space-y-2.5 px-3 pt-1 pb-4 pl-9">
        {hypothesis.checks.map((check) => (
          <Check key={check.check_id} check={check} />
        ))}
      </ul>
    </details>
  )
}

function EvidenceTable({ evidence }: { evidence: Diagnosis['evidence'] }) {
  return (
    <div className="max-h-80 overflow-auto">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-card text-xs text-muted-foreground shadow-[0_1px_0_var(--border)]">
          <tr>
            <th className={HEAD_CLASS}>Component</th>
            <th className={HEAD_CLASS}>Metric</th>
            <th className={HEAD_CLASS}>Peak</th>
            <th className={HEAD_CLASS}>Usual</th>
            <th className={HEAD_CLASS}>At</th>
          </tr>
        </thead>
        <tbody>
          {evidence.map((item) => {
            const unit = item.unit === 'count' ? '' : ` ${item.unit}`
            return (
              <tr
                key={`${item.component_key} ${item.metric}`}
                className="border-b last:border-0"
                title={item.observation}
              >
                <td className={CELL_CLASS}>
                  <ComponentLink componentKey={item.component_key} />
                </td>
                <td className={CELL_CLASS}>{item.metric_label}</td>
                <td className={`${CELL_CLASS} tabular-nums`}>
                  {item.observed_value === null
                    ? 'No data'
                    : `${formatNumber(Number(item.observed_value.toPrecision(4)))}${unit}`}
                </td>
                <td className={`${CELL_CLASS} text-muted-foreground tabular-nums`}>
                  {formatNumber(Number(item.baseline_value.toPrecision(4)))}
                  {unit}
                </td>
                <td className={`${CELL_CLASS} tabular-nums`}>{formatSimTime(item.at)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/** Conclusion first, then what it rests on. */
export function DiagnosisView({ investigation }: { investigation: Investigation }) {
  const { diagnosis } = investigation
  const [primary, ...others] = diagnosis.hypotheses
  const parts = diagnosis.confidence_parts
  const tested = new Set(diagnosis.hypotheses.map((hypothesis) => hypothesis.hypothesis))
  const untested = diagnosis.alternative_hypotheses.filter((name) => !tested.has(name))

  return (
    <Card className="py-5">
      <CardContent className="space-y-6 px-5">
        <div className="space-y-2">
          <h3 className="flex items-center gap-2 text-base font-semibold">
            {diagnosis.abstained && (
              <CircleHelp className="size-5 shrink-0 text-warning" aria-hidden />
            )}
            {diagnosis.headline}
          </h3>
          {diagnosis.abstain_reason && <p className="text-sm">{diagnosis.abstain_reason}</p>}
          <p className="max-w-3xl text-sm text-muted-foreground">
            {primary.summary} {diagnosis.topology_finding}
          </p>
        </div>

        <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <Fact label="Evidence score (not a probability)">
            <span className="tabular-nums">{diagnosis.confidence.toFixed(2)} of 1</span>
          </Fact>
          <Fact label="Checks met">
            <span className="tabular-nums">{formatShare(parts.coverage)}</span>
          </Fact>
          <Fact label="Lead over the next explanation">
            <span className="tabular-nums">
              {formatShare(primary.score - (others[0]?.score ?? 0))}
            </span>
          </Fact>
          <Fact label="Complete data">
            <span className="tabular-nums">{formatShare(parts.completeness)}</span>
          </Fact>
        </dl>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Part title="Evidence">
            <EvidenceTable evidence={diagnosis.evidence} />
          </Part>
          <Part title="Explanations tested">
            <div className="rounded-md border text-sm">
              {diagnosis.hypotheses.map((hypothesis, index) => (
                <Explanation
                  key={hypothesis.hypothesis}
                  hypothesis={hypothesis}
                  open={index === 0}
                />
              ))}
            </div>
            {untested.length > 0 && (
              <p className="text-sm text-muted-foreground">
                Also possible, but not tested: {untested.map(readable).join(', ')}.
              </p>
            )}
          </Part>
        </div>

        <Part title="What to check next">
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {diagnosis.recommended_checks.map((check) => (
              <li key={check.check_id}>{check.text}</li>
            ))}
          </ul>
        </Part>

        {diagnosis.is_fallback && (
          <p className="text-sm">
            The AI gave no usable answer, so the fixed rules picked the explanations as usual.
          </p>
        )}
        <p className="text-xs text-muted-foreground">
          {diagnosis.is_fallback
            ? 'Rule-based'
            : diagnosis.provider === 'demo'
              ? `Rule-based, ${diagnosis.agent_version}`
              : `Explanations picked by an AI and checked by fixed rules, ${diagnosis.agent_version}`}
          , {formatDateTime(investigation.created_at)}.
        </p>
        {(diagnosis.provider === 'demo' || diagnosis.is_fallback) && (
          <AskAi incidentId={investigation.incident_id} />
        )}
      </CardContent>
    </Card>
  )
}
