'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { Check, Eye, EyeOff, ImagePlus, KeyRound, Palette } from 'lucide-react'
// Not the hooks from /legacy: only these can show the browser check that Clerk
// asks for on a sign-in it finds suspicious.
import { useSignIn } from '@clerk/nextjs'
import { AuthShell } from '@/components/auth/auth-shell'
import { EmailCodeCard } from '@/components/auth/email-code-card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { SegmentedControl } from '@/components/ui/segmented-control'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { AuthFormError, clerkMessage, throwOnError } from '@/lib/clerk-errors'

type LoginMethod = 'password' | 'email'

export default function LoginPage() {
  const { signIn } = useSignIn()
  const [method, setMethod] = useState<LoginMethod>('password')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [checkingInbox, setCheckingInbox] = useState(false)
  // Which step Clerk emailed a code for: the sign-in itself, or the check it
  // adds after a correct password on a new browser (Device Trust).
  const [codeStep, setCodeStep] = useState<'first' | 'second' | null>(null)
  const leftRef = useRef(false)

  useEffect(() => {
    leftRef.current = false
    return () => {
      leftRef.current = true
    }
  }, [])

  // Finishes the sign-in, or moves on to the second code if Clerk wants one.
  async function finish() {
    if (signIn.status === 'complete') {
      throwOnError(
        await signIn.finalize({
          // A full load, because finalize also refreshes this page and that
          // refresh can cancel a router.push.
          navigate: ({ decorateUrl }) => window.location.assign(decorateUrl('/brands')),
        }),
      )
      return
    }
    if (
      (signIn.status === 'needs_client_trust' || signIn.status === 'needs_second_factor') &&
      signIn.supportedSecondFactors.some((factor) => factor.strategy === 'email_code')
    ) {
      await sendCode('second')
      setCodeStep('second')
      return
    }
    throw new AuthFormError('Unable to complete sign-in. Please try again.')
  }

  async function sendCode(step: 'first' | 'second') {
    throwOnError(
      step === 'second' ? await signIn.mfa.sendEmailCode() : await signIn.emailCode.sendCode(),
    )
  }

  async function handleCode(code: string) {
    throwOnError(
      codeStep === 'second'
        ? await signIn.mfa.verifyEmailCode({ code })
        : await signIn.emailCode.verifyCode({ code }),
    )
    await finish()
  }

  async function handlePassword(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)

    try {
      throwOnError(await signIn.password({ identifier: email, password }))
      await finish()
    } catch (err) {
      setError(clerkMessage(err))
    } finally {
      setLoading(false)
    }
  }

  async function handleEmail(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)

    try {
      throwOnError(await signIn.create({ identifier: email }))
      const strategies = signIn.supportedFirstFactors.map((factor) => factor.strategy)

      if (!strategies.includes('email_link')) {
        // Clerk apps email a code by default; the link is opt-in.
        if (!strategies.includes('email_code')) {
          throw new AuthFormError(
            'Email sign-in is not available for this account. Use your password.',
          )
        }
        await sendCode('first')
        setCodeStep('first')
        return
      }

      throwOnError(
        await signIn.emailLink.sendLink({
          verificationUrl: `${window.location.origin}/auth/verify`,
        }),
      )
      setCheckingInbox(true)
      setLoading(false)

      throwOnError(await signIn.emailLink.waitForVerification())
      if (leftRef.current) return
      if (signIn.firstFactorVerification.status === 'expired') {
        throw new AuthFormError('The email link has expired. Request a new one.')
      }
      await finish()
    } catch (err) {
      setError(clerkMessage(err))
    } finally {
      setCheckingInbox(false)
      setLoading(false)
    }
  }

  return (
    <AuthShell
      hero={
        <>
          Walk into <em className="text-[#6FB2C0]">your own studio.</em>
        </>
      }
      subcopy="Basar remembers your brand — kit, colors, tone — and hands back platform-ready images."
      features={[
        { icon: Palette, label: 'Your kit, colors, and tone — remembered' },
        { icon: ImagePlus, label: 'Every image, sized for the platform' },
        { icon: KeyRound, label: 'Bring your own OpenAI or Gemini key' },
      ]}
    >
      {codeStep ? (
        <EmailCodeCard
          key={codeStep}
          email={email}
          submitLabel="Log in"
          onVerify={handleCode}
          onResend={() => sendCode(codeStep)}
          onBack={() => setCodeStep(null)}
        />
      ) : checkingInbox ? (
        <Card className="shadow-sm">
          <CardHeader className="items-center text-center">
            <span className="mb-2 inline-flex h-[46px] w-[46px] items-center justify-center rounded-full bg-[color-mix(in_srgb,hsl(var(--success))_14%,white)] text-success">
              <Check className="h-5 w-5" />
            </span>
            <CardTitle className="text-[22px] font-semibold tracking-tight">Check your inbox</CardTitle>
            <CardDescription>
              We sent a sign-in link to <strong className="text-foreground">{email}</strong>. Open
              it in this browser to continue.
            </CardDescription>
          </CardHeader>
        </Card>
      ) : (
        <Card className="shadow-sm">
          <CardHeader>
            <CardTitle className="text-[22px] font-semibold tracking-tight">Log in</CardTitle>
            <CardDescription>
              Enter your email and password, or sign in by email.
            </CardDescription>
          </CardHeader>
          <form onSubmit={method === 'password' ? handlePassword : handleEmail}>
            <CardContent className="space-y-4">
              {error && (
                <div className="rounded-md bg-[color-mix(in_srgb,hsl(var(--destructive))_8%,white)] p-3 text-[13px] text-destructive">
                  {error}
                </div>
              )}
              <SegmentedControl
                aria-label="Sign-in method"
                className="w-full"
                value={method}
                onChange={setMethod}
                options={[
                  { value: 'password', label: 'Password' },
                  { value: 'email', label: 'Sign in by email' },
                ]}
              />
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
              {method === 'password' && (
                <div className="space-y-2">
                  <Label htmlFor="password">Password</Label>
                  <div className="relative">
                    <Input
                      id="password"
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                      autoComplete="current-password"
                      className="pr-10"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-muted-foreground hover:text-foreground"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                </div>
              )}
            </CardContent>
            <CardFooter className="flex flex-col gap-4">
              <Button type="submit" size="lg" className="w-full" disabled={loading}>
                {loading
                  ? method === 'password'
                    ? 'Logging in…'
                    : 'Sending email…'
                  : method === 'password'
                    ? 'Log in'
                    : 'Email me'}
              </Button>
              <p className="text-center text-[12px] text-muted-foreground">
                Don&apos;t have an account?{' '}
                <Link href="/signup" className="font-medium text-brand underline underline-offset-[2px]">
                  Sign up
                </Link>
              </p>
            </CardFooter>
          </form>
        </Card>
      )}
    </AuthShell>
  )
}
