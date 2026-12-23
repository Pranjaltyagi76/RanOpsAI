import { FileText } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { API_BASE_URL } from '@/lib/api'

/** The backend renders reports as pages of their own, made for printing. */
export function ReportLink({ kind, id }: { kind: 'incidents' | 'benchmarks'; id: string }) {
  return (
    <Button asChild size="sm" variant="outline">
      <a href={`${API_BASE_URL}/api/v1/reports/${kind}/${id}`} target="_blank" rel="noreferrer">
        <FileText aria-hidden />
        Open report
        <span className="sr-only"> (new tab)</span>
      </a>
    </Button>
  )
}
