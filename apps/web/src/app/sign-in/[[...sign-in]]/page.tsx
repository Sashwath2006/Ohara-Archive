import { SignIn } from "@clerk/nextjs";

export default function SignInPage() {
  return (
    <main className="min-h-screen flex flex-col items-center justify-center bg-background gap-8">
      <div className="text-center space-y-1">
        <p className="text-2xl font-bold tracking-tight">Ohara Archive</p>
        <p className="text-sm text-muted-foreground">Sign in to access your islands</p>
      </div>
      <SignIn />
    </main>
  );
}
