"""Built-in prior knowledge shared by encoder and decoder.

MATLAB header: our files are MATLAB 5 containers holding one byte array called "Delta".
Such a header is fixed except for its creation time and the array length, so it is stored
as a 4-byte time stamp.

WARMUP is a short hand-written text of common English words and wiki/XML markup.
The text model reads it before coding, so it starts with sensible statistics
(like the static dictionary of Brotli). It contains general language and format
knowledge only and was not copied from the sample files.
"""

from datetime import datetime, timedelta

_EPOCH = datetime(2000, 1, 1)
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")       # strftime would depend on the locale
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MAT_SIZE = 192


def mat_header(seconds, length):
    """The 192-byte header of a file created `seconds` after 2000 with an array of `length` bytes."""
    t = _EPOCH + timedelta(seconds=seconds)
    text = (f"MATLAB 5.0 MAT-file, Platform: MACI64, Created on: {_DAYS[t.weekday()]} {_MONTHS[t.month - 1]} "
            f"{t.day:2d} {t:%H:%M:%S} {t.year}")
    u4 = [0, 0, 0x4D490100, 14, length + 56, 6, 8, 6, 0, 5, 8, 1, length, 1, 5]   # tags, flags and sizes
    return (text.ljust(116).encode() + b"".join(v.to_bytes(4, "little") for v in u4)
            + b"Delta\0\0\0" + (2).to_bytes(4, "little") + length.to_bytes(4, "little"))


def parse_mat_header(data):
    """Seconds since 2000 if data starts with exactly such a header, else None."""
    try:
        f = data[:116].decode("ascii").split()
        h, m, s = map(int, f[10].split(":"))
        seconds = int((datetime(int(f[11]), _MONTHS.index(f[8]) + 1, int(f[9]), h, m, s) - _EPOCH).total_seconds())
        ok = 0 <= seconds < 1 << 32 and mat_header(seconds, len(data) - MAT_SIZE) == data[:MAT_SIZE]
        return seconds if ok else None
    except (ValueError, IndexError, OverflowError):
        return None


WARMUP = r"""<mediawiki xml:lang="en">
  <page>
    <title>History of Europe</title>
    <id>1000</id>
    <revision>
      <id>10000000</id>
      <timestamp>2005-01-01T00:00:00Z</timestamp>
      <contributor>
        <username>Example</username>
        <id>2000</id>
      </contributor>
      <minor />
      <comment>/* External links */ added link</comment>
      <text xml:space="preserve">#REDIRECT [[Europe]]</text>
    </revision>
  </page>
  <page>
    <title>United Kingdom</title>
    <id>2000</id>
    <revision>
      <id>20000000</id>
      <timestamp>2006-02-02T12:10:20Z</timestamp>
      <contributor>
        <ip>100.20.30.40</ip>
      </contributor>
      <comment>robot Adding: [[de:Beispiel]]</comment>
      <text xml:space="preserve">{{Infobox Country
| name = United Kingdom
| image = [[Image:Flag.png|thumb|right|200px|The flag of the country.]]
}}
'''The United Kingdom''' is a [[country]] in [[Europe]]. It was one of the first countries in the world to become an [[industry|industrial]] state, and it is also known as the &quot;UK&quot;.

== History ==
In the early [[19th century]], there were many people who had been living in the [[city]] for more than a hundred years. During the [[World War II|Second World War]], the government of the [[United States]] and other [[nation]]s were at war with [[Germany]]. After the war, he became the president of the American company which would have been able to use the system. This has been used in most of the different parts of the world, such as [[France]], [[Italy]] and [[Japan]], but it is not the only way that they could be made from their own work.

=== Development ===
The first version was released on [[January 1]], [[2000]] by the University of [[London]]. However, some of these are often called &quot;modern&quot; because they were written between [[1990]] and [[1995]]. He was born in [[New York City|New York]] on [[March 10]], [[1950]], and died in [[1999]]. His father was an English [[writer]], and his mother worked for the [[British Empire|British]] army. She said that her second book, ''The Last Story'', should be about what people think when they are with each other. There is no evidence that this number can be found where it does not exist.

Although the term is usually applied to a group of large areas, it may also refer to any small part of the same general form. For example, the number of members in this group increased from 10 to 25 million through the following years; since then, both have become very popular. Under international law, several important changes have taken place, including the development of new political, social, economic, and military power. According to the report, about 50% of the population will be under the control of the local government, while others believe that these events were the result of natural science.

== Geography and culture ==
The [[capital city|capital]] lies on the north side of the [[river]], near the border with the southern [[province]]. Its [[climate]] is warm in summer and cold in winter. Most of the land is used for [[agriculture]], and the main products are [[coal]], [[iron]], [[wheat]] and [[oil]]. The [[population]] was 250,000 at the [[2001]] census, with an average age of 35 years. Many [[English language|English]], [[French language|French]] and [[Spanish language|Spanish]] words come from [[Latin]] or [[Greek language|Greek]].

In [[mathematics]] and [[physics]], a [[function (mathematics)|function]] is defined as a relation between two sets. If the value is not equal to zero, then the result follows directly. The [[theory]] was first described by the [[Germany|German]] scientist in the late 1800s, who showed that the energy of a particle depends on its [[mass]] and its speed. These [[chemical compound|compounds]] have similar [[property|properties]] and react with [[water]], [[oxygen]] and other [[chemical element|elements]] at high [[temperature]]s.

The [[band (music)|band]] released their first [[album]] in [[1985]], followed by several successful [[single (music)|singles]]. The [[film]] was directed by one of his friends and received good reviews from critics. The [[game]] was published for [[Microsoft Windows]], and the player must find different objects in order to complete each level. [[Image:Map.jpg|left|250px|Map of the area]]

{| class="wikitable"
! Year !! Title !! Notes
|-
| 1999 || ''Example'' || 
|-
| align="center" | 2004 || ''Second example'' || Part of a series
|}

=== Notes and further reading ===
* [[Roman Catholic Church]], [[Christianity]], [[Islam]], [[Judaism]]
* ''[[The New York Times]]'', [[September 11]], [[2001]]
* {{main|Politics of the European Union}}
#[[November 5]] - [[King]] Henry, [[Queen]] Elizabeth (d. [[1603]])

== See also ==
* [[List of countries]]
* [[Music of the United Kingdom]]
* [[Computer science]]

== References ==
* Smith, John (1998). ''The History of the World''. Oxford University Press. ISBN 0123456789.
&lt;ref&gt;{{cite web | title = The Official Site | url = http://www.example.com/index.html | accessdate = 2006-01-01 }}&lt;/ref&gt;
&lt;br /&gt;&amp;nbsp;&amp;mdash; &lt;!-- comment --&gt;

== External links ==
* [http://www.example.org/ Official website]
* [http://en.example.com/news/2005/article.htm News article about the game]

{{stub}}

[[Category:1950 births]]
[[Category:Countries of Europe]]
[[Category:American films]]

[[cs:Dějiny]]
[[da:Historie]]
[[de:Geschichte]]
[[es:Historia]]
[[fi:Historia]]
[[fr:Histoire]]
[[he:היסטוריה]]
[[it:Storia]]
[[ja:歴史]]
[[nl:Geschiedenis]]
[[no:Historie]]
[[pl:Historia]]
[[pt:História]]
[[ru:История]]
[[sv:Historia]]
[[zh:歷史]]</text>
    </revision>
  </page>
""".encode()
