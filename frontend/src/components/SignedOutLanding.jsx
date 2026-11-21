import { SignInButton } from '@clerk/clerk-react'
import { Loader2 } from 'lucide-react'

export default function SignedOutLanding({ isLoaded }) {
  return (
    <div className="flex h-screen w-full items-center justify-center gemini-bg">
      <div className="text-center max-w-lg mx-auto px-6">
        <h1 className="text-5xl font-semibold mb-4 tracking-tight">
          <span className="welcome-gradient">Hello, coder.</span>
        </h1>
        <p className="text-muted-foreground text-lg mb-10">
          Your Socratic mentor for competitive programming.
        </p>
        {isLoaded ? (
          <SignInButton mode="modal">
            <button
              className="px-8 py-3 rounded-full text-sm font-medium text-white transition-all hover:opacity-90"
              style={{ background: 'linear-gradient(135deg,#8ab4f8,#c084fc)' }}
            >
              Get started
            </button>
          </SignInButton>
        ) : (
          <div className="flex justify-center p-4">
            <Loader2 className="animate-spin text-blue-400" />
          </div>
        )}
      </div>
    </div>
  )
}
