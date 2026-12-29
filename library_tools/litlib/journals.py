"""Abbreviations of journals' names, word by word, as in the international standard (ISO 4)."""
from __future__ import annotations

import re

from .text import ascii_fold

# Beginnings of words and their abbreviations, from the standard's list of title words; the longest
# beginning that fits counts. "=" after a beginning: the whole word only.
_WORDS = """
abstract abstr | academy acad | accelerator accel | acoustic acoust | acta= acta | activit act | advanced adv
advances adv | aeronautic aeronaut | algebra algebr | america am | analys anal | analytic anal | annal ann | annual annu
applicat appl | applied appl | archive arch | artificial artif | astronomical astron | astronomy astron
akademie akad | account acc | astrophysic astrophys | atmospher atmos | atom at | australian aust | biochemi biochem | bioinformatic bioinform
berichte= ber | biolog biol | biomedic biomed | biophysic biophys | british br | bulletin bull | canadian can | catalysis catal
cell= cell | ceramic ceram | chaos= chaos | chemical chem | chemisch chem | chemistry chem | chinese chin | classical class | clinical clin
combinatori comb | communication commun | composite compos | computation comput | computer comput | computing comput
condensed condens | conference conf | contemporary contemp | cosmolog cosmol | crystal cryst | current curr
czechoslovak czech | cybernetic cybern | data= data | design des | development dev | differential differ | digital digit | discussion discuss
dynamic dyn | earth= earth | ecolog ecol | econom econ | education educ | electric electr | electrochemi electrochem
electronic electron | elementary elem | energy= energy | engineering eng | environment environ | equation equ
ergodic ergod | european eur | evolution evol | experiment exp | foundation found | fisic fis | fortschritt fortschr | frontier front | function funct
general gen | geolog geol | geometr geom | gesellschaft ges | geophysic geophys | global glob | gravitation gravit | gravity grav
histor hist | industr ind | informati inf | innovati innov | instrument instrum | integra integr | intelligen intell
interdisciplinary interdiscip | international int | invention invent | italian ital | japanese jpn | journal j
laboratory lab | language lang | lecture lect | letter lett | light= light | logic= log | london lond | low= low
machine mach | magneti magn | management manage | material mater | mathemati math | measurement meas | mechanical mech
mechanics mech | medical med | medicine med | microscop microsc | modeling model | modelling model | modern mod
molecular mol | molecule mol | monatsheft monatsh | monthly mon | nanoscience nanosci | nanotechnolog nanotechnol | national natl | natural nat
nature= nat | naturforsch naturforsch | neuroscien neurosci | notice not | nuclear nucl | numerical numer | operat oper | optic opt
optoelectronic optoelectron | organic org | pacific pac | particle part | philosoph philos | physica= physica | physical phys
physics= phys | physik= phys | physikalisch phys | physiolog physiol | physique= phys | polonica= pol | polymer polym | probability probab | problem probl | proceedings proc | processing process
programm program | progress prog | psycholog psychol | publication publ | pure= pure | quarterly q | radiation radiat
radiophysic radiophys | recherche rech | record rec | relativity relativ | report rep | research res | review rev | royal r | sitzungsberichte sitzungsber | uspekhi= usp | wissenschaft wiss
russian russ | satellite satell | scandinav scand | science sci | scientifi sci | semiconductor semicond | sensor sens
series ser | simulation simul | society soc | software softw | soviet sov | space= space | spectroscop spectrosc
state= state | statistic stat | structur struct | studies stud | superconductiv supercond | supplement suppl | surface surf
survey surv | symposi symp | system syst | technical tech | technique tech | technolog technol | temperature temp
theoretical theor | theory= theory | thermal therm | thermodynamic thermodyn | topic top | topolog topol
transaction trans | transport transp | ultrasonic ultrason | universit univ | vacuum vac | vibration vib | zeitschrift z
aerospace aerosp | agricultur agric | antibiotic antibiot | antimicrob antimicrob | automati autom | bacteriolog bacteriol
bioengineer bioeng | biotechnolog biotechnol | botan bot | cardiolog cardiol | chemotherap chemother | climat clim
cognit cogn | comparat comp | deutsch dtsch | disease dis | divers divers | ecosystem ecosyst | electrical electr
endocrinolog endocrinol | entomolog entomol | epidemiolog epidemiol | expression expr | genetic genet | genom genom
geograph geogr | hydrolog hydrol | immunit immun | immunolog immunol | infecti infect | inorganic inorg | institut inst
knowledge knowl | learning learn | linguistic linguist | liquid liq | luminescen lumin | manufactur manuf | marin mar
memoir mem | metabol metab | metallurg metall | microbiolog microbiol | neurolog neurol | network netw | nutrition nutr
oncolog oncol | optimi optim | parasitolog parasitol | patholog pathol | pharmaceut pharm | pharmacolog pharmacol
photochemi photochem | product prod | psychiatr psychiatr | purificat purif | rational ration | robotic robot | safety saf | spacecraft spacecr
stochastic stoch | sustainab sustain | textile text | toxicolog toxicol | tradition tradit | tropic trop | veterinar vet
virolog virol | zoolog zool
astroparticle astropart | facult fac | ecole ec | normale norm | superieur super | societ soc | academi acad | comptes c | rendus r
reference ref | magazin mag | cimento cim | meteorolog meteorol | turbulen turbul | combustion combust | oceanograph oceanogr | hydraulic hydraul
hydrodynamic hydrodyn | nanostructur nanostruct | nonlinear nonlinear | theoretic theor | mesoscopic mesosc | crystallograph crystallogr
"""
_BEGINNINGS = dict(entry.split() for entry in _WORDS.replace("\n", " | ").split(" | ") if entry.strip())
_SMALL = {"a", "its", "an", "the", "of", "in", "on", "for", "to", "and", "&", "with", "at", "by", "from", "de", "des", "du", "la", "le", "les",
          "et", "der", "die", "das", "für", "und", "di", "del", "della", "e", "y", "il", "el", "al"}


def _word(word):
    """One word of a title: abbreviated with a dot, or as it is when nothing is known of it."""
    low = ascii_fold(word).lower()
    known = _BEGINNINGS.get(low + "=") or next(
        (_BEGINNINGS[low[:n]] for n in range(len(low), 2, -1) if low[:n] in _BEGINNINGS), None)
    if not known or len(known) >= len(low) or word.isupper():
        return word
    short = word[:len(known)] if len(low) == len(word) and low.startswith(known) else known   # with its accents
    short = short[0].upper() + short[1:]   # also "mathematicae": such names are cited with capitals
    return short if low.startswith(known) and low[len(known):] == "s" else short + "."


def abbreviate_words(journal):
    """A journal's name abbreviated by rule, for one that neither Crossref nor the usual names cover.

    Parameters
    ----------
    journal : str
        E.g. ``Journal of Modern Optics``.

    Returns
    -------
    str
        E.g. ``J. Mod. Opt.``; "" if the name has one word only, or no word that is known.
    """
    name, journal = journal, re.sub(r"\bSection (?=[A-Z]\b)", "", journal or "")   # "... Research Section A: Accelerators, ..."
    journal = re.sub(r"(?<=\s[A-Z]):.*", "", journal)   # the letter names it: "Physica A", "J. Phys. A"
    journal = re.sub(r"(?<=\s[A-Z]) Series \d+$", "", journal)   # as it does here: "Il Nuovo Cimento B Series 11"
    journal = re.sub(r"\b[ldLD]['\u2019](?=\w)", "", journal)   # "Annales de l'Institut Fourier"
    words = re.findall(r"[^\s,:]+", re.sub(r"(?<=\w{4})\. ", " ", journal))   # "Comptes Rendus. Mathématique"
    kept = [w for i, w in enumerate(words) if w.lower() not in _SMALL or (len(w) == 1 and w.isupper() and i)]   # "Physical Review A"
    if len(kept) < 2 or journal.isupper():
        return ""
    kept = ["Phys." if i and w.lower() == "physica" else w for i, w in enumerate(kept)]   # "Acta Physica", but "Physica A"
    kept = [w if not i else w[0].upper() + w[1:] for i, w in enumerate(kept)]   # "Communications on pure and applied mathematics"
    short = re.sub(r"\.\.+", ".", " ".join(re.sub(r"[^\W\d_]+", lambda m: _word(m[0]), w) for w in kept))
    return short if short != name else ""
