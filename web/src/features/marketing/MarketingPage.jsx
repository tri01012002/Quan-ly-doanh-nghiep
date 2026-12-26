import { api } from '../../lib/api.js'
import { canAny } from '../../lib/labels.js'
import { ErrorBanner } from '../../components/ui.jsx'
import { useLoad } from '../settings/common.jsx'
import Campaigns, { CampaignDetail } from './Campaigns.jsx'
import Comments from './Comments.jsx'
import Contents, { ContentCalendar, ContentDetail } from './Contents.jsx'
import LandingPages from './LandingPages.jsx'
import SiteArticles from './SiteArticles.jsx'
import { Forms, Sources } from './Sources.jsx'
import { seesComments, seesForms, seesPlans, seesSources } from './common.jsx'

const VIEWS = [
  ['campaigns', 'Chiến dịch', seesPlans], ['contents', 'Kho nội dung', seesPlans], ['calendar', 'Lịch đăng', seesPlans],
  ['pages', 'Trang đăng ký', (me) => canAny(me, 'landing.edit', 'landing.publish')], ['comments', 'Bình luận', seesComments],
  ['site', 'Bài trên web', seesPlans], ['sources', 'Nguồn khách & chi phí', seesSources], ['forms', 'Form trên web', seesForms],
]

/** Campaigns, content from idea to published, sign-up pages and fanpage comments (contract 6, 9, 10). */
export default function MarketingPage({ me, branch, branches, id, params }) {
  const views = VIEWS.filter(([, , show]) => show(me))
  const view = views.some(([k]) => k === params.view) ? params.view : views[0][0]
  const plans = seesPlans(me)
  const [options, error] = useLoad(() => (plans ? api('/marketing/options') : Promise.resolve({ people: [], can: {} })), [plans])
  const shared = { me, branch, branches, options, tz: branch.timezone }
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-3 sm:p-6">
        <div className="flex items-center justify-between gap-2">
          <h1 className="text-lg font-semibold text-slate-900">Marketing</h1>
          <a href="/site" target="_blank" rel="noreferrer" className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">Mở trang web</a>
        </div>
        {views.length > 1 && (
          <div className="flex gap-1 overflow-x-auto rounded-lg border border-slate-200 bg-white p-1">
            {views.map(([key, label]) => (
              <a key={key} href={`#/marketing?view=${key}`} aria-current={view === key ? 'page' : undefined}
                 className={`whitespace-nowrap rounded-md px-3 py-1.5 text-sm ${view === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>{label}</a>
            ))}
          </div>
        )}
        <ErrorBanner error={error} />
        {options && (
          <>
            {view === 'campaigns' && (id ? <CampaignDetail key={id} id={id} {...shared} /> : <Campaigns {...shared} />)}
            {view === 'contents' && (id ? <ContentDetail key={id} id={id} {...shared} /> : <Contents {...shared} params={params} />)}
            {view === 'calendar' && <ContentCalendar {...shared} />}
            {view === 'pages' && <LandingPages {...shared} />}
            {view === 'comments' && <Comments {...shared} />}
            {view === 'site' && <SiteArticles me={me} branch={branch} itemId={id} />}
            {view === 'sources' && <Sources branch={branch} />}
            {view === 'forms' && <Forms branch={branch} />}
          </>
        )}
      </div>
    </div>
  )
}
