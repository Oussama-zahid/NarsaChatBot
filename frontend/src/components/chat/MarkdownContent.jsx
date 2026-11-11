import { memo } from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { ExternalLink } from 'lucide-react';
import { isExternalUrl, safeUrl } from '@/utils/url';

/**
 * Rendu Markdown SÉCURISÉ des réponses de l'API :
 *  - le HTML brut est ignoré (skipHtml) : aucune injection de balises possible
 *  - les URL dangereuses (javascript:, data:…) sont neutralisées
 *  - les liens externes s'ouvrent dans un nouvel onglet avec rel="noopener noreferrer"
 *  - les images distantes ne sont pas chargées (texte alternatif affiché)
 */
const components = {
  a({ href, children }) {
    const url = safeUrl(href);
    if (!url) return <span>{children}</span>;
    const external = isExternalUrl(url);
    return (
      <a href={url} {...(external ? { target: '_blank', rel: 'noopener noreferrer nofollow' } : {})}>
        {children}
        {external && <ExternalLink className="ms-0.5 inline size-3 align-baseline" aria-hidden="true" />}
      </a>
    );
  },
  table({ children }) {
    return (
      <div className="md-table">
        <table>{children}</table>
      </div>
    );
  },
  img({ alt }) {
    return alt ? <span className="italic text-slate-500">[{alt}]</span> : null;
  },
};

const remarkPlugins = [remarkGfm];
const urlTransform = (url) => safeUrl(url) ?? '';

function MarkdownContent({ content }) {
  return (
    <div className="markdown">
      <Markdown remarkPlugins={remarkPlugins} components={components} urlTransform={urlTransform} skipHtml>
        {content}
      </Markdown>
    </div>
  );
}

export default memo(MarkdownContent);
