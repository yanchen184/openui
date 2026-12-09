import { getSession } from 'api/openui'
import { LOBBY_URL } from 'company'
import { Button } from 'components/ui/button'
import {
	Dialog,
	DialogContent,
	DialogDescription,
	DialogHeader,
	DialogTitle
} from 'components/ui/dialog'
import { useSetAtom } from 'jotai'
import Cookies from 'js-cookie'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { sessionAtom } from 'state'

export default function Register() {
	const { t } = useTranslation()
	const [error, setError] = useState<string | undefined>()
	const [open, setOpen] = useState(false)
	const setSessionData = useSetAtom(sessionAtom)

	useEffect(() => {
		const restoreSession = async () => {
			const session = await getSession()
			// Check if the response was a 404
			if (session === undefined) {
				setSessionData(undefined)
				setOpen(true)
			} else {
				setSessionData(session)
				setOpen(false)
			}
		}
		const errorMessage = Cookies.get('error')
		if (errorMessage) {
			setError(errorMessage)
			Cookies.remove('error')
		}
		restoreSession().catch((error_: unknown) => console.error(error_))
	}, [setSessionData])

	const title = t('Login')

	return (
		<Dialog
			open={open}
			onOpenChange={(op: boolean) => {
				// TODO: should reload the page when in mid-registration
				console.log(op)
			}}
		>
			<DialogContent noClose className='sm:max-w-[425px]'>
				<DialogHeader>
					<DialogTitle>{title}</DialogTitle>
					{error ? (
						<DialogDescription className='mb-2 text-red-500 dark:text-red-400'>
							{error}
						</DialogDescription>
					) : (
						<DialogDescription>
							{t('Please sign in from the AI tools lobby.')}
						</DialogDescription>
					)}
				</DialogHeader>
				<div className='items-center'>
					<Button asChild>
						<a href={LOBBY_URL}>{t('Go to the lobby')}</a>
					</Button>
				</div>
			</DialogContent>
		</Dialog>
	)
}
