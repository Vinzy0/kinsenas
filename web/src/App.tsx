// Routing and "who is logged in". Five pages, so a tiny router instead of a library.
import { useCallback, useEffect, useState } from 'react'
import { api, logOut, refresh, type Me } from './api'
import { AcceptInvite, Login, Signup } from './Auth'
import Checker from './Checker'
import EmployeeHome from './EmployeeHome'
import Owner from './Owner'
import { Wordmark } from './ui'

function usePath(): [string, (to: string) => void] {
  const [path, setPath] = useState(location.pathname)
  useEffect(() => {
    const onPop = () => setPath(location.pathname)
    addEventListener('popstate', onPop)
    return () => removeEventListener('popstate', onPop)
  }, [])
  const go = useCallback((to: string) => {
    history.pushState(null, '', to)
    setPath(to)
    scrollTo(0, 0)
  }, [])
  return [path, go]
}

export default function App() {
  const [path, go] = usePath()
  const [me, setMe] = useState<Me | null | undefined>(undefined) // undefined = still checking

  const loadMe = useCallback(async () => {
    setMe((await refresh()) ? await api<Me>('GET', '/me') : null)
  }, [])
  useEffect(() => {
    loadMe()
  }, [loadMe])

  const afterLogin = async () => {
    await loadMe()
    go('/app')
  }
  const onLogout = async () => {
    await logOut()
    setMe(null)
    go('/')
  }

  if (me === undefined) {
    return (
      <main className="grid min-h-dvh place-items-center">
        <Wordmark loading />
      </main>
    )
  }

  const invite = path.match(/^\/invite\/([^/]+)$/)
  if (invite) return <AcceptInvite token={invite[1]} done={afterLogin} />
  if (path === '/login') return <Login go={go} done={afterLogin} />
  if (path === '/signup') return <Signup go={go} done={afterLogin} />
  if (path === '/app') {
    if (!me) return <Login go={go} done={afterLogin} />
    return me.role === 'owner' ? <Owner me={me} onLogout={onLogout} /> : <EmployeeHome me={me} onLogout={onLogout} />
  }
  return <Checker go={(to) => go(to === '/login' && me ? '/app' : to)} />
}
