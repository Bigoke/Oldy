import json
R = {}
def add(region, rows):
    R[region] = rows
# (freq, id, display name, radio-browser search terms)
S = {}
def st(id, name, q, label=None):
    S[id] = {"id": id, "name": name, "q": q, "label": label or name}
st('5fm','5FM',['5FM'])
st('metro','Metro FM',['Metro FM'])
st('r2000','Radio 2000',['Radio 2000'])
st('safm','SAfm',['SAfm'])
st('rsg','RSG',['Radio Sonder Grense','RSG'])
st('ukhozi','Ukhozi FM',['Ukhozi'])
st('umhlobo','Umhlobo Wenene',['Umhlobo Wenene'])
st('lesedi','Lesedi FM',['Lesedi'])
st('thobela','Thobela FM',['Thobela'])
st('motsweding','Motsweding FM',['Motsweding'])
st('ligwa','Ligwalagwala FM',['Ligwalagwala'])
st('munghana','Munghana Lonene',['Munghana Lonene'])
st('ikwekwezi','iKwekwezi FM',['Ikwekwezi'])
st('phalaphala','Phalaphala FM',['Phalaphala'])
st('lotus','Lotus FM',['Lotus FM'])
st('goodhope','Good Hope FM',['Good Hope FM'])
st('trufm','TruFM',['Tru FM','TruFM'])
st('702','Radio 702',['702'])
st('947','947',['947'])
st('kaya','Kaya 959',['Kaya'])
st('jacaranda','Jacaranda FM',['Jacaranda'])
st('power','Power 98.7',['Power 98.7','Power FM'])
st('yfm','YFM',['YFM'])
st('hot1027','Hot 102.7',['Hot 102.7','Hot 1027'])
st('chai','Chai FM',['Chai FM'])
st('jozi','Jozi FM',['Jozi FM'])
st('vow','VOW FM',['VOW FM'])
st('alex','Alex FM',['Alex FM'])
st('cosmo','Cosmo FM',['Cosmo FM'])
st('starfm','Star FM',['Star FM'])
st('mixfm','Mix FM',['Mix FM'])
st('ujfm','UJFM',['UJFM','UJ FM'])
st('kofifi','Kofifi FM',['Kofifi'])
st('eldos','Eldos FM',['Eldos'])
st('ekfm','EK FM',['EK FM'])
st('midcities','Midcities 107.4',['Midcities'])
st('groot','Groot FM',['Groot FM'])
st('sosha','Sosha FM',['Sosha'])
st('tshwane','Tshwane FM',['Tshwane FM'])
st('pheli','Pheli FM',['Pheli'])
st('tutfm','TUT FM',['TUT FM'])
st('unisa','Unisa Radio',['Unisa Radio'])
st('impact','Impact Radio',['Impact Radio'])
st('pretoriafm','Pretoria FM',['Pretoria FM'])
st('tuks','Tuks FM',['Tuks FM','TuksFM'])
st('bush','Bush Radio',['Bush Radio'])
st('votc','Voice of the Cape',['Voice of the Cape'])
st('smile','Smile 90.4',['Smile 90.4','Smile FM'])
st('kaapsepunt','Kaap se Punt',['Kaap se Punt'])
st('onefm','One FM',['One FM 94'])
st('kfm','Kfm 94.5',['Kfm'])
st('fmr','Fine Music Radio',['Fine Music Radio'])
st('zibonele','Zibonele FM',['Zibonele'])
st('bok','Bok Radio',['Bok Radio'])
st('r786','Radio 786',['Radio 786'])
st('tygerberg','Radio Tygerberg',['Tygerberg'])
st('uct','UCT Radio',['UCT Radio'])
st('heart','Heart 104.9',['Heart 104.9','Heart FM'])
st('ccfm','CCFM',['CCFM'])
st('inanda','Inanda FM',['Inanda'])
st('itheku','Itheku FM',['Itheku'])
st('alansaar','Al Ansaar',['Al Ansaar'])
st('hindvani','Hindvani',['Hindvani'])
st('goodnews','Good News Radio',['Good News Community Radio','GNCR'])
st('ecr','East Coast Radio',['East Coast Radio'])
st('vibe','Vibe FM',['Vibe FM'])
st('imbokodo','Imbokodo FM',['Imbokodo'])
st('izwi','Izwi Lomzansi',['Izwi Lomzansi','Izwi Lomzanzi'])
st('gagasi','Gagasi FM',['Gagasi'])
st('highway','Highway Radio',['Highway Radio'])
st('vuma','Vuma FM',['Vuma'])
st('sunrise','Sunrise FM',['Sunrise FM'])
st('megazone','Megazone',['Megazone'])
st('dyr','DYR',['DYR'])
st('divine','Divine Touch',['Divine Touch'])
st('pefm','PE FM',['PEFM','PE FM'])
st('ifm','IFM',['IFM 88.3'])
st('luister','Luister FM',['Luister FM'])
st('algoa','Algoa FM',['Algoa'])
st('nkqubela','Nkqubela FM',['Nkqubela'])
st('kingfisher','Kingfisher FM',['Kingfisher FM'])
st('bayfm','Bay FM',['Bay FM'])
st('mdantsane','Mdantsane FM',['Mdantsane'])
st('linkfm','Link FM',['Link FM'])
st('izwilethemba','Izwi Lethemba',['Izwi Lethemba'])
st('kumkani','Kumkani FM',['Kumkani'])
st('wildcoast','Wild Coast Radio',['Wild Coast'])
st('motheo','Motheo FM',['Motheo'])
st('cityradio','City Radio',['City Radio 89.2'])
st('ofm','OFM',['OFM'])
st('kovsie','Kovsie FM',['Kovsie'])
st('rosestad','Radio Rosestad',['Rosestad'])
st('cutfm','CUT FM',['CUT FM'])
st('jouradio','Jou Radio',['Jou Radio'])
st('capricorn','Capricorn FM',['Capricorn FM'])
st('moletsi','Moletsi FM',['Moletsi'])
st('energy','Energy FM',['Energy FM'])

add('johannesburg', [(87.6,'eldos'),(88.1,'vow'),(88.4,'lesedi'),(89.1,'alex'),(89.6,'motsweding'),(90.1,'thobela'),(90.5,'cosmo'),
 (91.5,'ukhozi'),(91.9,'starfm'),(92.7,'702'),(93.2,'umhlobo'),(93.8,'mixfm'),(94.2,'jacaranda'),(94.7,'947'),(95.4,'ujfm'),
 (95.9,'kaya'),(96.4,'metro'),(97.2,'kofifi'),(98.0,'5fm'),(98.7,'power'),(99.2,'yfm'),(99.7,'r2000'),(101.5,'rsg'),(101.9,'chai'),
 (102.7,'hot1027'),(103.2,'munghana'),(103.6,'ekfm'),(105.1,'safm'),(105.8,'jozi'),(106.3,'ikwekwezi'),(106.8,'lotus'),(107.4,'midcities'),(107.8,'phalaphala')])
add('pretoria', [(87.9,'thobela'),(88.4,'lesedi'),(89.3,'ligwa'),(89.9,'5fm'),(90.5,'groot'),(91.0,'motsweding'),(91.5,'ukhozi'),(92.4,'metro'),
 (93.0,'sosha'),(93.6,'tshwane'),(94.2,'jacaranda'),(94.7,'947'),(95.0,'pheli'),(95.6,'munghana'),(96.2,'tutfm'),(96.8,'ikwekwezi'),
 (97.5,'r2000'),(98.7,'power'),(99.2,'yfm'),(100.1,'lotus'),(101.0,'rsg'),(102.7,'hot1027'),(103.0,'impact'),(104.2,'pretoriafm'),(104.6,'safm'),
 (106.0,'702'),(107.2,'tuks'),(107.8,'phalaphala'),(98.9,'unisa')])
add('capetown', [(89.0,'5fm'),(89.5,'bush'),(90.4,'smile'),(90.7,'kaapsepunt'),(91.3,'votc'),(92.5,'umhlobo'),(93.0,'metro'),(94.0,'onefm'),
 (94.5,'kfm'),(96.2,'goodhope'),(97.8,'lotus'),(98.2,'zibonele'),(98.6,'r2000'),(98.9,'bok'),(100.4,'r786'),(101.3,'fmr'),(103.0,'rsg'),
 (104.0,'tygerberg'),(104.5,'uct'),(104.9,'heart'),(106.6,'safm'),(107.5,'ccfm')])
add('durban', [(87.7,'lotus'),(88.4,'inanda'),(89.0,'itheku'),(89.9,'5fm'),(90.4,'alansaar'),(90.8,'ukhozi'),(91.5,'hindvani'),(92.0,'umhlobo'),
 (93.0,'metro'),(93.6,'goodnews'),(94.0,'ecr'),(94.7,'vibe'),(96.8,'imbokodo'),(97.3,'r2000'),(98.0,'izwi'),(99.5,'gagasi'),(101.5,'highway'),
 (103.0,'vuma'),(103.4,'sunrise'),(104.4,'safm'),(104.8,'megazone'),(105.1,'dyr'),(106.6,'lesedi'),(107.2,'divine')])
add('gqeberha', [(87.6,'pefm'),(87.9,'metro'),(88.3,'ifm'),(89.2,'5fm'),(90.6,'luister'),(91.0,'umhlobo'),(93.8,'lotus'),(94.2,'algoa'),
 (97.0,'nkqubela'),(97.5,'r2000'),(103.8,'kingfisher'),(107.9,'bayfm')])
add('eastlondon', [(88.5,'5fm'),(89.5,'mdantsane'),(91.6,'umhlobo'),(93.8,'izwilethemba'),(94.8,'algoa'),(95.8,'kumkani'),(97.1,'linkfm'),
 (98.1,'r2000'),(98.6,'wildcoast'),(101.6,'rsg'),(104.1,'trufm'),(105.2,'safm'),(107.7,'metro')])
add('bloemfontein', [(88.5,'motheo'),(89.2,'cityradio'),(89.9,'lesedi'),(91.6,'5fm'),(94.8,'umhlobo'),(96.2,'ofm'),(97.0,'kovsie'),
 (100.6,'rosestad'),(105.8,'cutfm')])
add('polokwane', [(87.8,'pretoriafm'),(88.3,'thobela'),(91.0,'jouradio'),(91.4,'5fm'),(94.6,'jacaranda'),(96.0,'capricorn'),(97.9,'r2000'),
 (98.6,'moletsi'),(99.6,'munghana'),(101.4,'rsg'),(102.1,'energy'),(103.1,'phalaphala'),(104.1,'ikwekwezi'),(105.0,'safm'),(106.7,'metro')])
order = ['johannesburg','pretoria','capetown','durban','gqeberha','eastlondon','bloemfontein','polokwane']
out = {"regions": [], "stations": list(S.values())}
names = {'johannesburg':'Johannesburg','pretoria':'Pretoria','capetown':'Cape Town','durban':'Durban','gqeberha':'Gqeberha','eastlondon':'East London','bloemfontein':'Bloemfontein','polokwane':'Polokwane'}
for r in order:
    rows = sorted(R[r])
    for a,b in zip(rows,rows[1:]):
        assert b[0]-a[0] > 0.19, (r,a,b)
    for f,i in rows: assert i in S, i
    out["regions"].append({"id": r, "name": names[r], "dial": [{"f": f, "s": i} for f, i in rows]})
json.dump(out, open('/home/claude/oldy/app/src/main/assets/stations.json','w'), indent=1)
print(sum(len(R[r]) for r in order), len(S))
