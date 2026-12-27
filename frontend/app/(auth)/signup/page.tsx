'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { ArrowLeft, Check, ImagePlus, KeyRound, Palette } from 'lucide-react'
import { isClerkAPIResponseError } from '@clerk/nextjs/errors'
// Core 3 moved the classic custom-flow hooks to /legacy. They still support
// email code and link flows and setActive, which this page relies on.
import { useSignUp } from '@clerk/nextjs/legacy'
import { AuthShell } from '@/components/auth/auth-shell'
import { EmailCodeCard } from '@/components/auth/email-code-card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'

// The form only collects email and password. Anything else the Clerk app
// requires would leave the sign-up unfinished after the email is verified.
class SignUpSettingsError extends Error {
  constructor(fields: string[]) {
    super(
      `Your Clerk app also requires: ${fields.join(', ').replace(/_/g, ' ')}. In the Clerk dashboard, open User & authentication, make it optional, then sign up again.`,
    )
  }
}

function clerkMessage(err: unknown): string {
  if (err instanceof SignUpSettingsError) return err.message
  if (isClerkAPIResponseError(err) && err.errors[0]?.longMessage) {
    return err.errors[0].longMessage
  }
  return 'Something went wrong. Please try again.'
}

export default function SignUpPage() {
  const { isLoaded, signUp, setActive } = useSignUp()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  // How Clerk verifies the email: a code by default, a link if the app enables it.
  const [verifying, setVerifying] = useState<'code' | 'link' | null>(null)
  const [loading, setLoading] = useState(false)
  const cancelFlowRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    return () => {
      cancelFlowRef.current?.()
    }
  }, [])

  async function finish(sessionId: string) {
    if (!setActive) return
    await setActive({ session: sessionId })
    // A full load, because setActive also refreshes this page and that refresh
    // can cancel a router.push.
    window.location.assign('/brands')
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    if (!isLoaded || !signUp || !setActive) return
    setLoading(true)
    cancelFlowRef.current?.()

    try {
      const created = await signUp.create({
        emailAddress: email,
        password,
      })

      if (created.status === 'complete' && created.createdSessionId) {
        await finish(created.createdSessionId)
        return
      }
      if (created.missingFields.length > 0) throw new SignUpSettingsError(created.missingFields)

      if (!created.verifications.emailAddress.supportedStrategies.includes('email_link')) {
        await created.prepareEmailAddressVerification({ strategy: 'email_code' })
        setVerifying('code')
        return
      }

      const { startEmailLinkFlow, cancelEmailLinkFlow } = created.createEmailLinkFlow()
      cancelFlowRef.current = cancelEmailLinkFlow

      setVerifying('link')
      setLoading(false)

      const attempt = await startEmailLinkFlow({
        redirectUrl: `${window.location.origin}/auth/verify`,
      })

      if (attempt.status === 'complete' && attempt.createdSessionId) {
        await finish(attempt.createdSessionId)
        return
      }
      if (attempt.missingFields.length > 0) throw new SignUpSettingsError(attempt.missingFields)
      setVerifying(null)
      setError('That link did not work or has expired. Sign up again to get a new one.')
    } catch (err) {
      setVerifying(null)
      setError(clerkMessage(err))
    } finally {
      setLoading(false)
    }
  }

  async function handleCode(code: string) {
    if (!signUp) return
    const attempt = await signUp.attemptEmailAddressVerification({ code })
    if (attempt.status === 'complete' && attempt.createdSessionId) {
      await finish(attempt.createdSessionId)
      return
    }
    if (attempt.missingFields.length > 0) throw new SignUpSettingsError(attempt.missingFields)
    throw new Error(`Unexpected sign-up status: ${attempt.status}`)
  }

  const hero = verifying ? (
    <>
      Your studio is <em className="text-[#6FB2C0]">almost open.</em>
    </>
  ) : (
    <>
      Give your brand <em className="text-[#6FB2C0]">vision.</em>
    </>
  )

  return (
    <AuthShell
      hero={hero}
      subcopy="One warm interview, your own keys, and every asset sized for the platform."
      features={[
        { icon: Palette, label: 'One warm interview, then you’re set' },
        { icon: KeyRound, label: 'Bring your own OpenAI or Gemini key' },
        { icon: ImagePlus, label: 'Every preset, sized correctly' },
      ]}
    >
      {verifying === 'code' ? (
        <EmailCodeCard
          email={email}
          submitLabel="Verify and continue"
          onVerify={handleCode}
          onResend={async () => signUp?.prepareEmailAddressVerification({ strategy: 'email_code' })}
          onBack={() => setVerifying(null)}
          errorMessage={clerkMessage}
        />
      ) : verifying === 'link' ? (
        <Card className="shadow-sm">
          <CardHeader className="items-center text-center">
            <span className="mb-2 inline-flex h-[46px] w-[46px] items-center justify-center rounded-full bg-[color-mix(in_srgb,hsl(var(--success))_14%,white)] text-success">
              <Check className="h-5 w-5" />
            </span>
            <CardTitle className="text-[22px] font-semibold tracking-tight">Check your email</CardTitle>
            <CardDescription>
              We sent a confirmation link to <strong className="text-foreground">{email}</strong>. Open
              it in this browser to activate your account.
            </CardDescription>
          </CardHeader>
          <CardFooter>
            <Button asChild variant="secondary" size="lg" className="w-full">
              <Link href="/login">
                <ArrowLeft className="h-4 w-4" />
                Back to login
              </Link>
            </Button>
          </CardFooter>
        </Card>
      ) : (
        <Card className="shadow-sm">
          <CardHeader>
            <CardTitle className="text-[22px] font-semibold tracking-tight">Create an account</CardTitle>
            <CardDescription>
              Enter your email and password to get started.
            </CardDescription>
          </CardHeader>
          <form onSubmit={handleSubmit}>
            <CardContent className="space-y-4">
              {error && (
                <div className="rounded-md bg-[color-mix(in_srgb,hsl(var(--destructive))_8%,white)] p-3 text-[13px] text-destructive">
                  {error}
                </div>
              )}
              <div className="space-y-2">
                <Label htmlFor="email">Email</Label>
                <Input
                  id="email"
                  type="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  autoComplete="email"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="password">Password</Label>
                <Input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  minLength={8}
                  autoComplete="new-password"
                />
                <p className="text-[12px] text-muted-foreground">At least 8 characters.</p>
              </div>
              <div id="clerk-captcha" />
            </CardContent>
            <CardFooter className="flex flex-col gap-4">
              <Button type="submit" size="lg" className="w-full" disabled={loading || !isLoaded}>
                {loading ? 'Creating account…' : 'Sign up'}
              </Button>
              <p className="text-center text-[12px] text-muted-foreground">
                Already have an account?{' '}
                <Link href="/login" className="font-medium text-brand underline underline-offset-[2px]">
                  Log in
                </Link>
              </p>
            </CardFooter>
          </form>
        </Card>
      )}
    </AuthShell>
  )
}
