'use client'

import { useState } from 'react'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

interface EmailCodeCardProps {
  email: string
  submitLabel: string
  /** Checks the code and finishes the flow. Throws when Clerk rejects it. */
  onVerify: (code: string) => Promise<void>
  onResend: () => Promise<unknown>
  onBack: () => void
  errorMessage: (err: unknown) => string
}

/** The step that asks for the 6-digit code Clerk emailed. */
export function EmailCodeCard({
  email,
  submitLabel,
  onVerify,
  onResend,
  onBack,
  errorMessage,
}: EmailCodeCardProps) {
  const [code, setCode] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'verify' | 'resend' | null>(null)
  const [resent, setResent] = useState(false)

  async function run(kind: 'verify' | 'resend', action: () => Promise<unknown>) {
    setError(null)
    setResent(false)
    setBusy(kind)
    try {
      await action()
      if (kind === 'resend') setResent(true)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <Card className="shadow-sm">
      <CardHeader>
        <CardTitle className="text-[22px] font-semibold tracking-tight">Check your email</CardTitle>
        <CardDescription>
          Enter the 6-digit code we sent to <strong className="text-foreground">{email}</strong>.
        </CardDescription>
      </CardHeader>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void run('verify', () => onVerify(code))
        }}
      >
        <CardContent className="space-y-4">
          {error && (
            <div
              role="alert"
              className="rounded-md bg-[color-mix(in_srgb,hsl(var(--destructive))_8%,white)] p-3 text-[13px] text-destructive"
            >
              {error}
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="code">Verification code</Label>
            <Input
              id="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
              required
              autoFocus
            />
            <p role="status" className="text-[12px] text-muted-foreground">
              {resent ? 'We sent a new code.' : 'It can take a minute to arrive.'}
            </p>
          </div>
        </CardContent>
        <CardFooter className="flex flex-col gap-4">
          <Button
            type="submit"
            size="lg"
            className="w-full"
            disabled={busy !== null || code.length < 6}
          >
            {busy === 'verify' ? 'Checking…' : submitLabel}
          </Button>
          <div className="flex w-full justify-between">
            <Button type="button" variant="link" size="sm" onClick={onBack} disabled={busy !== null}>
              Back
            </Button>
            <Button
              type="button"
              variant="link"
              size="sm"
              onClick={() => void run('resend', onResend)}
              disabled={busy !== null}
            >
              {busy === 'resend' ? 'Sending…' : 'Send a new code'}
            </Button>
          </div>
        </CardFooter>
      </form>
    </Card>
  )
}
