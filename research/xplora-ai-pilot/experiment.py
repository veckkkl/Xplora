from pathlib import Path
import re
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix, ConfusionMatrixDisplay
P=Path(__file__).parent
fields=['stage','aspect','sentiment','urgency']
maps=[dict(u='unknown',s='stay',out='check_out',b='booking',**{'in':'check_in'}),dict(o='other',cl='cleanliness',st='staff',pr='price',co='comfort',lo='location',fa='facilities',fo='food'),dict(n='neutral',p='positive',neg='negative',m='mixed'),dict(l='low',m='medium',h='high')]
df=pd.read_csv(P/'sample_raw.csv')
for col, sentinel in [('Negative_Review','No Negative'),('Positive_Review','No Positive')]:
    df[col]=df[col].fillna('').str.strip().replace({sentinel:''})
    df[col]=df[col].str.replace(r'\b[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b','[EMAIL]',regex=True)
    df[col]=df[col].str.replace(r'\b(?:\+\d[\d ()-]{8,}\d)\b','[PHONE]',regex=True)
llm=pd.DataFrame([[m[x] for m,x in zip(maps,line.split())] for line in (P/'llm_labels.txt').read_text().splitlines() if line.strip()],columns=fields)
assert len(df)==len(llm)==80

def baseline(n,p):
    n=n.lower(); p=p.lower()
    n='' if n.strip() in {'n a','nothing','nothing to say','nothing really','we had to leave'} else n
    t=n or p
    def hit(pattern,text=t): return bool(re.search(pattern,text))
    stage='check_out' if hit(r'check.?out|double charged|invoice') else 'booking' if hit(r'reservation|cancelled|booking') else 'check_in' if hit(r'check.?in|arrival|arrived|room was not ready|registration') else 'stay' if t else 'unknown'
    patterns=[('cleanliness',r'clean|dirty|dust|grout'),('staff',r'staff|reception|concierge|service'),('food',r'breakfast|food|restaurant|beer|drink|coffee|bar\b'),('facilities',r'wifi|wi.fi|elevator|parking|shower|pool|fridg|fridige|light|bathroom'),('comfort',r'bed|room|noise|noisy|sleep|pillow|heating|air con|window'),('price',r'price|expensive|charge|cost|value'),('location',r'location|station|centre|center|walk|metro|near')]
    matches=[(re.search(pat,t).start(),a) for a,pat in patterns if hit(pat)]
    aspect=min(matches)[1] if matches else 'other'
    sentiment='mixed' if n and p else 'negative' if n else 'positive' if p else 'neutral'
    urgency='high' if n and hit(r'unsafe|fire|danger|security',n) else 'medium' if n and hit(r'not ready|wait|didn.t work|not work|noisy|noise|double charged|cancelled|complain|no wifi|no wi.fi|leak|uncomfortable',n) else 'low'
    return stage,aspect,sentiment,urgency
rules=pd.DataFrame([baseline(n,p) for n,p in zip(df.Negative_Review,df.Positive_Review)],columns=fields)
out=pd.concat([df,llm.add_prefix('llm_'),rules.add_prefix('rules_')],axis=1)
for f in fields: out['human_'+f]=''
out.to_csv(P/'reviews_and_labels.csv',index=False,encoding='utf-8-sig')
metrics=[]; errors=[]; per=[]
for f,m in zip(fields,maps):
    labels=sorted(set(llm[f])|set(rules[f]))
    a,b=llm[f],rules[f]
    pr,re,fs,_=precision_recall_fscore_support(a,b,average='macro',labels=labels,zero_division=0)
    metrics.append([f,accuracy_score(a,b),pr,re,fs,len(a),sum(a!=b)])
    pr,re,fs,sup=precision_recall_fscore_support(a,b,labels=labels,zero_division=0)
    per.extend([[f,l,x,y,z,k] for l,x,y,z,k in zip(labels,pr,re,fs,sup)])
    for i in out.index[a!=b]: errors.append([int(df.source_row[i]),f,a[i],b[i],df.Negative_Review[i],df.Positive_Review[i]])
    cm=confusion_matrix(a,b,labels=labels)
    pd.DataFrame(cm,index=labels,columns=labels).to_csv(P/f'matrix_{f}.csv')
    fig,ax=plt.subplots(figsize=(8,6)); ConfusionMatrixDisplay(cm,display_labels=labels).plot(ax=ax,xticks_rotation=35,colorbar=False); ax.set(xlabel='Rule-based labels',ylabel='LLM labels (not human gold)',title=f'Agreement matrix: {f}'); fig.tight_layout(); fig.savefig(P/f'matrix_{f}.png',dpi=150); plt.close(fig)
met=pd.DataFrame(metrics,columns=['task','agreement','macro_precision_vs_llm','macro_recall_vs_llm','macro_f1_vs_llm','n','disagreements']); met.to_csv(P/'agreement_metrics.csv',index=False)
pd.DataFrame(per,columns=['task','label','precision_vs_llm','recall_vs_llm','f1_vs_llm','support_llm']).to_csv(P/'per_class.csv',index=False)
pd.DataFrame(errors,columns=['source_row','task','llm_label','rules_label','negative_review','positive_review']).to_csv(P/'disagreements.csv',index=False,encoding='utf-8-sig')
for f in ['sentiment','aspect','urgency']:
    tab=pd.crosstab(llm.stage,llm[f]); tab.to_csv(P/f'journey_{f}.csv'); ax=tab.plot.bar(stacked=True,figsize=(9,5)); ax.set(title=f'Customer journey: {f} (LLM labels)',ylabel='Reviews'); plt.xticks(rotation=20); plt.tight_layout(); plt.savefig(P/f'journey_{f}.png',dpi=150); plt.close()
ax=met.set_index('task')[['agreement','macro_f1_vs_llm']].plot.bar(figsize=(8,5)); ax.set_ylim(0,1); ax.set_title('Rule-based vs LLM: agreement, not validated accuracy'); plt.xticks(rotation=0); plt.tight_layout(); plt.savefig(P/'agreement.png',dpi=150); plt.close()
print(met.to_string(index=False))
