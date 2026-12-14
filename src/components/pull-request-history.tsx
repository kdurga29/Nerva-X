import type { PullRequestAnalysis } from '@/lib/api';

export function PullRequestHistory({items}:{items:PullRequestAnalysis[]}) {
  const installUrl=process.env.NEXT_PUBLIC_GITHUB_APP_INSTALL_URL;
  return <article className="panel" aria-label="Pull request analysis history"><h3>Pull request analysis</h3>
    {!items.length&&<p>No pull request analyses yet. Import this public GitHub repository to connect it, then install the CodePulse GitHub App.</p>}
    {installUrl&&<p><a href={installUrl} target="_blank" rel="noreferrer">Connect GitHub App</a> to enable signed pull-request webhooks.</p>}
    {items.map(item=><div className="dependency-row" key={item.id}><span><b>{item.repository}#{item.number}</b><small>{item.title || 'Untitled pull request'} · {item.state}</small></span>
      <span>{item.summary?`${item.summary.changed||0} changed · ${item.summary.affected||0} affected · ${item.summary.recommended||0} tests`:item.error||'Queued'}</span>
      {item.comment_url&&<a href={item.comment_url} target="_blank" rel="noreferrer">View comment</a>}</div>)}
  </article>;
}
