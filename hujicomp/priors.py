"""Built-in prior knowledge shared by encoder and decoder.

WARMUP is a short hand-written text of common English words and wiki/XML markup.
The text model reads it before coding, so it starts with sensible statistics
(like the static dictionary of Brotli). It contains general language and format
knowledge only and was not copied from the sample files.
"""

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
