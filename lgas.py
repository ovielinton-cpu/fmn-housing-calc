"""The states of Nigeria with their 774 local governments, for the weather. Made by build_tools/places/make_lgas.py: don't
change it by hand. From GeoNames (geonames.org), CC BY 4.0."""
# * begins a state; name=other name|north|east
AREAS = """\
*Abia State
Aba North|5.09|7.39
Aba South|5.11|7.37
Arochukwu|5.39|7.91
Bende|5.56|7.63
Ikwuano|5.41|7.57
Isiala Ngwa North|5.24|7.41
Isiala Ngwa South|5.36|7.39
Isuikwuato|5.73|7.50
Obingwa|5.13|7.46
Ohafia|5.63|7.83
Osisioma|5.16|7.32
Ugwunagbo|5.01|7.34
Ukwa East|4.89|7.36
Ukwa West|4.91|7.32
Umuahia North|5.52|7.49
Umuahia South|5.51|7.45
Umunneochi|5.99|7.39
*Abuja (FCT)
Abaji|8.48|6.94
Abuja Municipal=AMAC|9.06|7.50
Bwari|9.28|7.38
Gwagwalada|8.94|7.08
Kuje|8.88|7.23
Kwali|8.88|7.02
*Adamawa State
Demsa|9.46|12.15
Fufore|9.22|12.65
Ganye|8.43|12.05
Girei|9.28|12.46
Gombi|10.17|12.74
Guyuk|9.91|11.93
Hong|10.23|12.93
Jada|8.76|12.16
Lamurde|9.61|11.79
Madagali|10.81|13.46
Maiha|10.00|13.22
Mayo-Belwa|9.05|12.06
Michika|10.62|13.39
Mubi North|10.27|13.27
Mubi South|10.16|13.30
Numan|9.46|12.03
Shelleng|9.90|12.01
Song|9.83|12.62
Toungo|8.12|12.05
Yola North|9.21|12.48
Yola South|9.25|12.44
*Akwa Ibom State
Abak|4.98|7.79
Eastern Obolo|4.54|7.75
Eket|4.64|7.92
Esit Eket|4.66|8.06
Essien Udim|5.13|7.66
Etim Ekpo|5.00|7.61
Etinan|4.84|7.85
Ibeno|4.57|7.98
Ibesikpo Asutan|4.92|7.96
Ibiono Ibom|5.19|7.90
Ika|5.02|7.54
Ikono|5.31|7.71
Ikot Abasi|4.57|7.55
Ikot Ekpene|5.18|7.71
Ini|5.36|7.75
Itu|5.20|7.98
Mbo|4.66|8.25
Mkpat Enin|4.73|7.75
Nsit Atai|4.83|8.04
Nsit Ibom|4.86|7.91
Nsit Ubium|4.77|7.93
Obot Akara|5.26|7.58
Okobo|4.85|8.13
Onna|4.62|7.87
Oron|4.82|8.24
Oruk Anam|4.81|7.61
Udung Uko|4.75|8.23
Ukanafun|4.87|7.56
Uruan|5.03|8.02
Urue-Offong/Oruko|4.75|8.17
Uyo|5.05|7.93
*Anambra State
Aguata|6.02|7.09
Anambra East|6.34|6.85
Anambra West|6.45|6.73
Anaocha|6.10|7.02
Awka North|6.33|6.99
Awka South|6.21|7.07
Ayamelum|6.47|6.93
Dunukofia|6.21|6.97
Ekwusigo|5.96|6.85
Idemili North|6.15|6.86
Idemili South|6.06|6.86
Ihiala|5.85|6.86
Njikoka|6.19|6.99
Nnewi North|6.02|6.92
Nnewi South|5.94|6.93
Ogbaru|6.01|6.75
Onitsha North|6.15|6.79
Onitsha South|6.13|6.78
Orumba North|6.04|7.21
Orumba South|5.97|7.24
Oyi|6.27|6.92
*Bauchi State
Alkaleri|10.27|10.33
Bauchi|10.31|9.84
Bogoro|9.67|9.61
Dambam|11.68|10.71
Darazo|11.00|10.41
Dass|10.00|9.52
Gamawa|12.13|10.54
Ganjuwa|10.69|9.76
Giade|11.39|10.20
Itas/Gadau|11.86|9.96
Jama'are|11.67|9.93
Katagum|11.67|10.19
Kirfi|10.41|10.40
Misau|11.31|10.47
Ningi|11.08|9.57
Shira|11.41|10.01
Tafawa Balewa|9.76|9.55
Toro|10.06|9.07
Warji|11.18|9.75
Zaki|12.29|10.35
*Bayelsa State
Brass|4.37|6.45
Ekeremor|5.06|5.78
Kolokuma/Opokuma|5.12|6.30
Nembe|4.54|6.40
Ogbia|4.69|6.32
Sagbama|5.16|6.20
Southern Ijaw|4.81|6.08
Yenagoa|4.93|6.27
*Benue State
Ado|6.80|7.97
Agatu|7.89|7.91
Apa|7.65|7.88
Buruku|7.46|9.20
Gboko|7.32|9.00
Guma|7.82|8.86
Gwer East|7.30|8.48
Gwer West|7.58|8.20
Katsina-Ala|7.17|9.28
Konshisha|7.08|8.67
Kwande|6.89|9.23
Logo|7.51|9.35
Makurdi|7.73|8.52
Obi|7.02|8.32
Ogbadibo|7.10|7.66
Ohimini|7.21|7.95
Oju|6.85|8.42
Okpokwu|7.04|7.81
Otukpo|7.31|8.07
Tarka|7.56|8.89
Ukum|7.54|9.65
Ushongo|7.13|9.02
Vandeikya|6.78|9.07
*Borno State
Abadam|13.67|13.34
Askira/Uba|10.65|12.91
Bama|11.52|13.69
Bayo|10.35|11.61
Biu|10.61|12.19
Chibok|10.87|12.85
Damboa|11.16|12.76
Dikwa|12.04|13.92
Gubio|12.50|12.78
Guzamala|12.92|13.57
Gwoza|11.08|13.70
Hawul|10.53|12.29
Jere|11.93|13.23
Kaga|11.81|12.49
Kala/Balge|12.27|14.47
Konduga|11.65|13.42
Kukawa|13.13|13.74
Kwaya Kusar|10.50|11.84
Mafa|11.92|13.60
Magumeri|12.11|12.83
Maiduguri|11.85|13.16
Marte|12.37|13.83
Mobbar|13.11|12.51
Monguno|12.67|13.61
Ngala|12.37|14.21
Nganzai|12.49|13.21
Shani|10.22|12.06
*Cross River State
Abi|5.89|8.02
Akamkpa|5.31|8.36
Akpabuyo|4.88|8.48
Bakassi|4.82|8.60
Bekwarra|6.69|8.94
Biase|5.62|8.10
Boki|6.28|8.92
Calabar Municipal|4.96|8.33
Calabar South|4.86|8.34
Etung|5.86|8.72
Ikom|6.08|8.62
Obanliku|6.55|9.22
Obubra|6.08|8.33
Obudu|6.67|9.16
Odukpani|5.13|8.34
Ogoja|6.66|8.80
Yakurr|5.81|8.08
Yala|6.60|8.64
*Delta State
Aniocha North|6.32|6.48
Aniocha South|6.18|6.52
Bomadi|5.16|5.92
Burutu|5.35|5.51
Ethiope East|5.60|6.00
Ethiope West|5.94|5.67
Ika North East|6.18|6.20
Ika South|6.25|6.19
Isoko North|5.55|6.23
Isoko South|5.46|6.21
Ndokwa East|5.55|6.53
Ndokwa West|5.71|6.43
Okpe|5.64|5.89
Oshimili North|6.36|6.59
Oshimili South|6.20|6.73
Patani|5.23|6.19
Sapele|5.89|5.68
Udu|5.45|5.87
Ughelli North|5.49|6.00
Ughelli South|5.44|5.88
Ukwuani|5.85|6.15
Uvwie|5.56|5.78
Warri North|6.00|5.46
Warri South-West|5.50|5.37
Warri South|5.52|5.75
*Ebonyi State
Abakaliki|6.26|8.21
Afikpo North|5.89|7.94
Afikpo South|5.76|7.82
Ebonyi|6.32|8.11
Ezza North|6.27|7.97
Ezza South|6.16|8.04
Ikwo|6.10|8.15
Ishielu|6.43|7.82
Ivo|5.86|7.55
Izzi|6.41|8.23
Ohaozara|6.05|7.77
Ohaukwu|6.40|7.96
Onicha|6.15|7.80
*Edo State
Akoko-Edo|7.29|6.10
Egor|6.38|5.61
Esan Central|6.74|6.22
Esan North-East|6.75|6.40
Esan South-East|6.66|6.38
Esan West|6.74|6.14
Etsako Central|7.09|6.50
Etsako East|7.11|6.69
Etsako West|7.07|6.26
Igueben|6.60|6.24
Ikpoba-Okha|6.27|5.71
Oredo|6.34|5.63
Orhionmwon|6.29|6.03
Ovia North-East|6.73|5.39
Ovia South-West|6.57|5.35
Owan East|6.97|6.04
Owan West|6.90|5.93
Uhunmwonde|6.62|5.98
*Ekiti State
Ado Ekiti|7.62|5.22
Efon|7.66|4.92
Ekiti East|7.74|5.67
Ekiti South-West|7.60|5.10
Ekiti West|7.70|5.04
Emure|7.44|5.46
Gbonyin=Aiyekire|7.65|5.55
Ido-Osi|7.85|5.18
Ijero|7.82|5.07
Ikere|7.50|5.23
Ikole|7.79|5.51
Ilejemeje|7.95|5.23
Irepodun/Ifelodun|7.67|5.13
Ise/Orun|7.46|5.42
Moba|7.99|5.12
Oye|7.80|5.33
*Enugu State
Aninri|6.03|7.57
Awgu|6.07|7.48
Enugu East|6.51|7.51
Enugu North|6.44|7.50
Enugu South|6.39|7.51
Ezeagu|6.37|7.27
Igbo Etiti|6.67|7.37
Igbo Eze North|6.98|7.46
Igbo Eze South|6.92|7.40
Isi-Uzo|6.78|7.71
Nkanu East|6.33|7.65
Nkanu West|6.31|7.55
Nsukka|6.85|7.35
Oji River|6.26|7.27
Udenu|6.92|7.52
Udi|6.32|7.42
Uzo-Uwani|6.51|7.10
*Gombe State
Akko|10.05|11.21
Balanga|9.97|11.68
Billiri|9.89|11.22
Dukku|10.82|10.77
Funakaye|10.85|11.43
Gombe|10.29|11.17
Kaltungo|9.82|11.31
Kwami|10.47|11.29
Nafada|11.10|11.33
Shongom|9.78|11.28
Yamaltu/Deba|10.21|11.39
*Imo State
Aboh Mbaise|5.48|7.27
Ahiazu Mbaise|5.54|7.27
Ehime Mbano|5.66|7.30
Ezinihitte Mbaise|5.46|7.33
Ideato North|5.85|7.10
Ideato South|5.77|7.15
Ihitte/Uboma|5.62|7.35
Ikeduru|5.58|7.10
Isiala Mbano|5.69|7.24
Isu|5.68|7.07
Mbaitoli|5.58|7.02
Ngor Okpala|5.34|7.15
Njaba|5.73|7.01
Nkwerre|5.76|7.10
Nwangele|5.73|7.12
Obowo|5.55|7.36
Oguta|5.71|6.81
Ohaji/Egbema|5.54|6.76
Okigwe|5.83|7.35
Onuimo|5.78|7.22
Orlu|5.80|7.04
Orsu|5.83|6.93
Oru East|5.76|6.95
Oru West|5.73|6.89
Owerri Municipal|5.48|7.03
Owerri North|5.46|7.10
Owerri West|5.47|6.97
*Jigawa State
Auyo|12.33|9.94
Babura|12.77|9.02
Birnin Kudu|11.45|9.48
Birniwa|12.79|10.24
Buji|11.66|9.73
Dutse|11.76|9.34
Gagarawa|12.41|9.53
Garki|12.43|9.19
Gumel|12.63|9.39
Guri|12.73|10.42
Gwaram|11.28|9.88
Gwiwa|12.78|8.34
Hadejia|12.45|10.04
Jahun|12.08|9.63
Kafin Hausa|12.24|9.91
Kaugama|12.47|9.74
Kazaure|12.65|8.41
Kiri Kasama|12.69|10.25
Kiyawa|11.78|9.61
Maigatari|12.81|9.45
Malam Madori|12.56|9.88
Miga|12.24|9.71
Ringim|12.15|9.16
Roni|12.66|8.27
Sule Tankarkar|12.67|9.23
Taura|12.23|9.28
Yankwashi|12.77|8.51
*Kaduna State
Birnin Gwari|10.66|6.54
Chikun|10.46|7.64
Giwa|11.32|7.45
Igabi|10.78|7.50
Ikara|11.18|8.22
Jaba|9.46|8.01
Jema'a|9.58|8.29
Kachia|9.87|7.95
Kaduna North|10.53|7.44
Kaduna South|10.47|7.41
Kagarko|9.49|7.70
Kajuru|10.32|7.68
Kaura|9.67|8.46
Kauru|10.58|8.15
Kubau|10.96|8.39
Kudan|11.27|7.65
Lere|10.41|8.69
Makarfi|11.38|7.88
Sabon Gari|11.16|7.70
Sanga|9.23|8.46
Soba|11.03|7.94
Zangon Kataf|9.78|8.29
Zaria|10.99|7.70
*Kano State
Ajingi|11.97|9.04
Albasu|11.67|9.14
Bagwai|12.16|8.14
Bebeji|11.67|8.26
Bichi|12.23|8.24
Bunkure|11.70|8.54
Dala|12.01|8.51
Dambatta=Danbatta|12.44|8.52
Dawakin Kudu|11.84|8.60
Dawakin Tofa|12.10|8.33
Doguwa|10.74|8.74
Fagge|12.03|8.53
Gabasawa|12.10|8.89
Garko|11.65|8.80
Garun Mallam|11.69|8.37
Gaya|11.86|9.00
Gezawa|12.10|8.75
Gwale|11.98|8.50
Gwarzo|11.92|7.93
Kabo|11.86|8.17
Kano Municipal|12.00|8.52
Karaye|11.78|8.02
Kibiya|11.53|8.66
Kiru|11.70|8.13
Kumbotso|11.89|8.50
Kunchi|12.50|8.27
Kura|11.77|8.43
Madobi|11.78|8.29
Makoda|12.38|8.46
Minjibir|12.18|8.66
Nassarawa|12.01|8.55
Rano|11.56|8.58
Rimin Gado|11.97|8.25
Rogo|11.55|7.82
Shanono|12.05|7.99
Sumaila|11.53|8.96
Takai|11.58|9.11
Tarauni|11.96|8.54
Tofa|12.06|8.27
Tsanyawa|12.30|7.99
Tudun Wada|11.25|8.40
Ungogo|12.09|8.50
Warawa|11.91|8.77
Wudil|11.81|8.84
*Katsina State
Bakori|11.56|7.42
Batagarawa|12.91|7.61
Batsari|12.76|7.25
Baure|12.84|8.75
Bindawa|12.67|7.81
Charanchi|12.67|7.73
Dan Musa|12.26|7.33
Dandume|11.46|7.13
Danja|11.38|7.56
Daura|13.03|8.32
Dutsin Ma|12.45|7.50
Dutsi|12.83|8.14
Faskari|11.72|7.03
Funtua|11.52|7.31
Ingawa|12.64|8.05
Jibia|13.09|7.23
Kafur|11.65|7.69
Kaita|13.08|7.74
Kankara|11.93|7.41
Kankia|12.55|7.82
Katsina|12.99|7.60
Kurfi|12.67|7.48
Kusada|12.47|7.98
Mai'Adua|13.18|8.23
Malumfashi|11.79|7.62
Mani|12.85|7.88
Mashi|12.98|7.95
Matazu|12.24|7.67
Musawa|12.13|7.67
Rimi|12.85|7.71
Sabuwa|11.17|7.12
Safana|12.41|7.41
Sandamu|12.96|8.36
Zango|13.05|8.49
*Kebbi State
Aliero|12.29|4.47
Arewa Dandi|12.55|3.82
Argungu|12.74|4.53
Augie|12.89|4.60
Bagudo|11.40|4.23
Birnin Kebbi|12.45|4.20
Bunza|12.09|4.02
Dandi|11.85|3.65
Fakai|11.55|4.98
Gwandu|12.50|4.64
Jega|12.22|4.38
Kalgo|12.33|4.20
Koko/Besse|11.27|4.43
Maiyama|12.08|4.37
Ngaski|10.23|4.62
Sakaba|11.07|5.60
Shanga|11.21|4.58
Suru|11.65|4.06
Wasagu/Danko|11.40|5.49
Yauri|10.84|4.74
Zuru|11.44|5.23
*Kogi State
Adavi|7.59|6.22
Ajaokuta|7.51|6.48
Ankpa|7.40|7.63
Bassa|7.90|7.06
Dekina|7.69|7.04
Ibaji|6.88|6.68
Idah|7.11|6.74
Igalamela/Odolu|7.17|6.83
Ijumu|7.84|5.97
Kabba/Bunu|7.83|6.08
Kogi=Koton Karfe|8.09|6.80
Lokoja|7.80|6.74
Mopa-Muro|8.10|5.89
Ofu|7.24|6.92
Ogori/Magongo|7.47|6.15
Okehi|7.62|6.20
Okene|7.55|6.24
Olamaboro|7.22|7.56
Omala|7.87|7.51
Yagba East|8.29|5.82
Yagba West|8.25|5.55
*Kwara State
Asa|8.31|4.53
Baruten|9.26|3.32
Edu|8.85|5.42
Ekiti|8.07|5.26
Ifelodun|8.82|4.98
Ilorin East|8.58|4.72
Ilorin South|8.45|4.72
Ilorin West|8.49|4.52
Irepodun|8.13|5.10
Isin|8.28|5.02
Kaiama|9.61|3.94
Moro|8.94|4.78
Offa|8.15|4.72
Oke Ero|8.09|5.14
Oyun|8.11|4.66
Pategi=Patigi|8.73|5.76
*Lagos State
Agege|6.62|3.33
Ajeromi-Ifelodun|6.45|3.33
Alimosho|6.54|3.26
Amuwo-Odofin|6.47|3.28
Apapa|6.45|3.36
Badagry|6.42|2.88
Epe|6.56|3.99
Eti-Osa|6.45|3.44
Ibeju-Lekki|6.44|3.93
Ifako-Ijaiye|6.64|3.32
Ikeja|6.60|3.34
Ikorodu|6.62|3.51
Kosofe|6.58|3.39
Lagos Island|6.46|3.39
Lagos Mainland|6.49|3.38
Mushin|6.53|3.35
Ojo|6.47|3.15
Oshodi-Isolo|6.56|3.34
Shomolu=Somolu|6.54|3.37
Surulere|6.50|3.36
*Nasarawa State
Akwanga|8.91|8.41
Awe|8.10|9.14
Doma|8.39|8.36
Karu|9.01|7.66
Keana|8.15|8.80
Keffi|8.85|7.87
Kokona|8.85|8.13
Lafia|8.49|8.52
Nasarawa Eggon|8.71|8.54
Nasarawa|8.54|7.71
Obi|8.37|8.77
Toto|8.39|7.08
Wamba|8.94|8.60
*Niger State
Agaie|9.01|6.32
Agwara|10.71|4.58
Bida|9.08|6.01
Borgu|9.89|4.51
Bosso|9.68|6.48
Chanchaga|9.62|6.55
Edati|9.13|5.54
Gbako|9.40|6.03
Gurara|9.28|6.99
Katcha|8.76|6.31
Kontagora|10.40|5.47
Lapai|9.04|6.57
Lavun|9.20|5.59
Magama|10.50|4.90
Mariga|10.83|5.83
Mashegu|9.97|5.78
Mokwa|9.29|5.05
Munya|10.02|7.11
Paikoro|9.44|6.63
Rafi|10.19|6.25
Rijau|11.10|5.26
Shiroro|9.87|6.71
Suleja|9.18|7.18
Tafa|9.23|7.23
Wushishi|9.73|6.07
*Ogun State
Abeokuta North|7.23|3.17
Abeokuta South|7.16|3.35
Ado-Odo/Ota|6.69|3.23
Ewekoro|6.93|3.22
Ifo|6.81|3.20
Ijebu East|6.74|4.16
Ijebu North East|6.89|4.01
Ijebu North|6.97|4.00
Ijebu Ode|6.82|3.92
Ikenne|6.87|3.72
Imeko Afon|7.45|2.84
Ipokia|6.52|2.84
Obafemi Owode|6.95|3.51
Odeda|7.23|3.52
Odogbolu|6.84|3.76
Ogun Waterside|6.49|4.40
Remo North|6.99|3.68
Sagamu=Shagamu|6.85|3.65
Yewa North=Egbado North|7.24|3.03
Yewa South=Egbado South|6.89|3.01
*Ondo State
Akoko North East|7.53|5.75
Akoko North West|7.64|5.76
Akoko South East|7.45|5.91
Akoko South West|7.46|5.80
Akure North|7.37|5.25
Akure South|7.25|5.19
Ese Odo|6.36|4.87
Idanre|6.99|5.21
Ifedore|7.41|5.06
Ilaje|6.35|4.81
Ile Oluji/Okeigbo|7.21|4.87
Irele|6.49|4.87
Odigbo|6.75|4.88
Okitipupa|6.55|4.70
Ondo East|7.17|4.96
Ondo West|7.09|4.84
Ose|6.93|5.77
Owo|7.20|5.59
*Osun State
Atakunmosa East|7.50|4.83
Atakunmosa West|7.59|4.62
Ayedaade|7.48|4.35
Ayedire|7.62|4.25
Boluwaduro|7.95|4.79
Boripe|7.90|4.69
Ede North|7.74|4.44
Ede South|7.66|4.46
Egbedore|7.77|4.40
Ejigbo|7.90|4.31
Ife Central|7.48|4.56
Ife East|7.37|4.60
Ife North|7.52|4.44
Ife South|7.18|4.70
Ifedayo|7.98|4.99
Ifelodun|7.91|4.67
Ila|8.02|4.90
Ilesa East=Ilesha East|7.60|4.76
Ilesa West=Ilesha West|7.63|4.74
Irepodun|7.84|4.49
Irewole|7.37|4.19
Isokan|7.35|4.18
Iwo|7.64|4.18
Obokun|7.79|4.73
Odo Otin|8.02|4.67
Olaoluwa|7.75|4.23
Olorunda|7.87|4.58
Oriade|7.68|4.82
Orolu|7.86|4.48
Osogbo|7.77|4.56
*Oyo State
Afijio|7.76|3.92
Akinyele|7.53|3.91
Atiba|7.87|3.94
Atisbo|8.55|3.45
Egbeda|7.38|4.05
Ibadan North East|7.37|3.93
Ibadan North West|7.38|3.91
Ibadan North|7.41|3.89
Ibadan South East|7.33|3.90
Ibadan South West|7.35|3.87
Ibarapa Central|7.43|3.29
Ibarapa East|7.54|3.42
Ibarapa North|7.54|3.22
Ido|7.47|3.76
Irepo|9.08|3.85
Iseyin|7.97|3.60
Itesiwaju|8.21|3.41
Iwajowa|8.00|3.09
Kajola|8.03|3.35
Lagelu|7.50|4.08
Ogbomosho North|8.13|4.24
Ogbomosho South|8.07|4.24
Ogo Oluwa|7.93|4.13
Olorunsogo|8.75|4.13
Oluyole|7.23|3.86
Ona Ara|7.28|4.03
Oorelope|8.84|3.76
Oriire|8.24|4.17
Oyo East|7.88|4.02
Oyo West|7.85|3.93
Saki East|8.62|3.61
Saki West|8.67|3.39
Surulere|8.09|4.39
*Plateau State
Barkin Ladi|9.54|8.89
Bassa|9.94|8.74
Bokkos|9.30|8.99
Jos East|9.99|9.11
Jos North|9.93|8.89
Jos South|9.79|8.86
Kanam|9.37|9.96
Kanke|9.37|9.62
Langtang North|9.14|9.79
Langtang South|8.73|9.79
Mangu|9.52|9.10
Mikang|9.02|9.61
Pankshin|9.33|9.44
Qua'an Pan|8.94|9.24
Riyom|9.64|8.76
Shendam|8.88|9.53
Wase|9.09|9.96
*Rivers State
Abua/Odual|4.86|6.65
Ahoada East|5.08|6.65
Ahoada West|5.09|6.47
Akuku-Toru|4.56|6.75
Andoni|4.48|7.41
Asari-Toru|4.74|6.86
Bonny|4.44|7.23
Degema|4.73|6.77
Eleme|4.79|7.12
Emohua|4.88|6.86
Etche|5.14|7.14
Gokana|4.65|7.28
Ikwerre|5.00|6.87
Khana|4.68|7.37
Obio/Akpor|4.89|7.00
Ogba/Egbema/Ndoni|5.34|6.66
Ogu/Bolo|4.72|7.20
Okrika|4.74|7.08
Omuma|5.09|7.23
Opobo/Nkoro|4.56|7.44
Oyigbo|4.79|7.31
Port Harcourt|4.78|7.01
Tai|4.72|7.26
*Sokoto State
Binji|13.22|4.91
Bodinga|12.84|5.15
Dange/Shuni|12.85|5.35
Gada|13.75|5.66
Goronyo|13.44|5.67
Gudu|13.47|4.68
Gwadabawa|13.36|5.24
Illela|13.73|5.30
Isa|13.20|6.40
Kebbe|12.13|4.73
Kware|13.22|5.27
Rabah|13.12|5.51
Sabon Birni|13.56|6.32
Shagari|12.63|4.99
Silame|13.04|4.85
Sokoto North|13.06|5.24
Sokoto South|13.04|5.26
Tambuwal|12.41|4.65
Tangaza|13.30|4.97
Tureta|12.59|5.54
Wamakko|13.03|5.10
Wurno|13.29|5.42
Yabo|12.72|5.01
*Taraba State
Ardo-Kola|8.70|11.26
Bali|8.16|10.97
Donga|7.72|10.05
Gashaka|7.51|11.36
Gassol|8.64|10.77
Ibi|8.18|9.74
Jalingo|8.89|11.36
Karim Lamido|9.31|11.19
Kurmi|7.23|10.62
Lau|9.21|11.28
Sardauna|6.87|11.21
Takum|7.41|10.04
Ussa|7.20|10.05
Wukari|7.87|9.78
Yorro|8.95|11.51
Zing|8.99|11.75
*Yobe State
Bade|12.87|11.04
Bursari|12.50|11.50
Damaturu|11.75|11.96
Fika|11.29|11.31
Fune|11.68|11.34
Geidam|12.89|11.93
Gujba|11.27|12.01
Gulani|10.94|11.68
Jakusko|12.37|10.77
Karasuwa|12.90|10.81
Machina|13.14|10.05
Nangere|11.85|11.07
Nguru|12.88|10.46
Potiskum|11.71|11.08
Tarmuwa|12.15|11.77
Yunusari|13.10|12.11
Yusufari|13.22|10.88
*Zamfara State
Anka|12.11|5.93
Bakura|12.71|5.87
Birnin Magaji/Kiyaw|12.56|6.89
Bukkuyum|12.14|5.47
Bungudu|12.27|6.55
Gummi|12.14|5.12
Gusau|12.17|6.66
Kaura Namoda|12.59|6.59
Maradun|12.57|6.24
Maru|12.33|6.40
Shinkafi|13.07|6.51
Talata Mafara|12.57|6.06
Tsafe|11.96|6.92
Zurmi|12.78|6.78
"""
