import { createContext, useContext, useEffect, useState } from 'react';
import { ClerkProvider, useAuth, useUser } from '@clerk/clerk-react';

const PUBLISHABLE_KEY = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;

const AuthContext = createContext(null);

const defaultAuthValue = {
  isLoaded: true,
  isSignedIn: true,
  userId: 'guest_user',
  user: { firstName: 'Coder', fullName: 'Guest Coder' },
  getToken: async () => null,
  signOut: async () => {},
};

export function ClerkAuthProvider({ children }) {
  if (!PUBLISHABLE_KEY) {
    return (
      <AuthContext.Provider value={defaultAuthValue}>
        {children}
      </AuthContext.Provider>
    );
  }

  return (
    <ClerkProvider publishableKey={PUBLISHABLE_KEY}>
      <AuthProviderInner>{children}</AuthProviderInner>
    </ClerkProvider>
  );
}

function AuthProviderInner({ children }) {
  const { isLoaded, isSignedIn, userId, getToken, signOut } = useAuth();
  const { user } = useUser();
  const [isReady, setIsReady] = useState(false);

  useEffect(() => {
    if (isLoaded) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setIsReady(true);
    }
  }, [isLoaded]);

  return (
    <AuthContext.Provider
      value={{
        isLoaded: isReady,
        isSignedIn: isReady && isSignedIn,
        userId: isReady ? userId : null,
        user,
        getToken,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuthContext() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuthContext must be used within a ClerkAuthProvider');
  }
  return context;
}