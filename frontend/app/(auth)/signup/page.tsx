'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { ArrowLeft, Check, ImagePlus, KeyRound, Palette } from 'lucide-react'
// Not the hooks from /legacy: only these can show the browser check that new
// Clerk apps ask for on a sign-up they find suspicious.
import { useSignUp } from '@clerk/nextjs'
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
import { AuthFormError, clerkMessage, missingFieldsError, throwOnError } from '@/lib/clerk-errors'

export default function SignUpPage() {
  const { signUp } = useSignUp()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  // How Clerk verifies the email: a code by default, a link if the app enables it.
  const [verifying, setVerifying] = useState<'code' | 'link' | null>(null)
  const [loading, setLoading] = useState(false)
  const leftRef = useRef(false)

  useEffect(() => {
    leftRef.current = false
    return () => {
      leftRef.current = true
    }
  }, [])

  // Call once the email is verified.
  async function finish() {
    if (signUp.status !== 'complete') {
      if (signUp.missingFields.length > 0) throw missingFieldsError(signUp.missingFields)
      throw new AuthFormError('Sign-up is not finished yet. Please try again.')
    }
    throwOnError(
      await signUp.finalize({
        // A full load, because finalize also refreshes this page and that
        // refresh can cancel a router.push.
        navigate: ({ decorateUrl }) => window.location.assign(decorateUrl('/brands')),
      }),
    )
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)

    try {
      throwOnError(await signUp.password({ emailAddress: email, password }))

      if (signUp.status === 'complete') {
        await finish()
        return
      }
      if (signUp.missingFields.length > 0) throw missingFieldsError(signUp.missingFields)

      if (!signUp.verifications.emailAddress.supportedStrategies.includes('email_link')) {
        throwOnError(await signUp.verifications.sendEmailCode())
        setVerifying('code')
        return
      }

      throwOnError(
        await signUp.verifications.sendEmailLink({
          verificationUrl: `${window.location.origin}/auth/verify`,
        }),
      )
      setVerifying('link')
      setLoading(false)

      throwOnError(await signUp.verifications.waitForEmailLinkVerification())
      if (leftRef.current) return
      if (signUp.verifications.emailAddress.status !== 'verified') {
        throw new AuthFormError(
          'That link did not work or has expired. Sign up again to get a new one.',
        )
      }
      await finish()
    } catch (err) {
      setVerifying(null)
      setError(clerkMessage(err))
    } finally {
      setLoading(false)
    }
  }

  async function handleCode(code: string) {
    throwOnError(await signUp.verifications.verifyEmailCode({ code }))
    await finish()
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
          onResend={async () => throwOnError(await signUp.verifications.sendEmailCode())}
          onBack={() => setVerifying(null)}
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
              <Button type="submit" size="lg" className="w-full" disabled={loading}>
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
