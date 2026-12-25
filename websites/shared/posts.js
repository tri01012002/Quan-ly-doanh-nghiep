// Bài viết từ website APEC cũ, đã bỏ các câu cam kết. Dạng JSON để máy chủ cũng đọc được tiêu đề.
const POSTS = [
 {
  "id": "so-sanh-dan-su-veneer-va-boc-rang-su",
  "group": "Tư vấn điều trị",
  "title": "Nên chọn dán sứ Veneer hay bọc răng sứ?",
  "summary": "Phân biệt rõ độ mài răng, chỉ định lâm sàng và độ bền giữa mặt dán sứ Veneer siêu mỏng và mão răng toàn sứ.",
  "min": 4,
  "pic": "veneer",
  "source": [
   "ADA MouthHealthy",
   "https://www.mouthhealthy.org/all-topics-a-z/veneers"
  ],
  "body": [
   [
    "Điểm khác biệt cốt lõi giữa Veneer và bọc sứ",
    [
     "Veneer là mặt dán mỏng che mặt trước răng. Mão sứ bao phủ thân răng và có thể phù hợp khi răng cần được bảo vệ hoặc phục hồi hình thể. Lượng mô răng cần sửa soạn phụ thuộc vào vị trí răng, tình trạng men răng và loại phục hình."
    ]
   ],
   [
    "Khi nào nên ưu tiên dán sứ Veneer?",
    [
     "Có thể cân nhắc Veneer khi muốn cải thiện màu sắc, hình dáng, khe thưa nhẹ hoặc vết mẻ nhỏ ở răng cửa. Bác sĩ sẽ kiểm tra men răng, nướu và khớp cắn trước khi chỉ định. Nếu cần lấy bớt men răng, phần men đã lấy đi không thể phục hồi."
    ]
   ],
   [
    "Trường hợp nên chọn bọc răng toàn sứ",
    [
     "Mão sứ có thể được cân nhắc khi thân răng mất nhiều mô hoặc cần che phủ để bảo vệ cấu trúc còn lại. Sau điều trị tủy, lựa chọn phục hình phụ thuộc vào vị trí răng và lượng mô răng còn lại. Khi khám, hãy hỏi bác sĩ vì sao phương án được đề xuất phù hợp và còn lựa chọn bảo tồn nào khác."
    ]
   ]
  ]
 },
 {
  "id": "trong-rang-implant-quy-trinh-va-luu-y",
  "group": "Tư vấn điều trị",
  "title": "Trồng răng Implant: Quy trình và những điều cần biết",
  "summary": "Khám phá các bước cơ bản trong điều trị Implant, điều kiện thực hiện và cách chăm sóc sau phục hình.",
  "min": 5,
  "pic": "implant",
  "source": [
   "Mayo Clinic",
   "https://www.mayoclinic.org/tests-procedures/dental-implant-surgery/about/pac-20384622"
  ],
  "body": [
   [
    "Tại sao mất răng cần phục hồi sớm?",
    [
     "Khi một chiếc răng bị mất đi và không được phục hồi kịp thời, vùng xương hàm tại vị trí đó sẽ dần tiêu biến theo thời gian, đồng thời các răng kế cận có xu hướng nghiêng đổ vào khoảng trống gây lệch khớp cắn và ảnh hưởng khả năng ăn nhai."
    ]
   ],
   [
    "Các bước cơ bản khi cấy ghép Implant",
    [
     "Bác sĩ thăm khám, xem tiền sử sức khỏe và đánh giá xương hàm trên phim phù hợp. Nếu đủ điều kiện, bác sĩ đặt trụ Implant, theo dõi quá trình xương tích hợp quanh trụ rồi mới hoàn tất phần răng phục hình. Nếu thiếu xương, có thể cần ghép xương. Thời gian lành thương thay đổi theo từng người và có thể kéo dài vài tháng."
    ]
   ],
   [
    "Chăm sóc sau khi phục hình Implant",
    [
     "Sau thủ thuật, thực hiện hướng dẫn về ăn uống, vệ sinh và tái khám của bác sĩ. Khi đã gắn răng phục hình, tiếp tục chải răng, làm sạch kẽ răng hằng ngày và khám định kỳ. Nếu đau hoặc sưng tăng lên sau thủ thuật, hãy liên hệ phòng khám để được kiểm tra."
    ]
   ]
  ]
 },
 {
  "id": "nieng-rang-invisalign-va-mac-cai-nen-chon-loai-nao",
  "group": "Tư vấn điều trị",
  "title": "Niềng răng trong suốt Invisalign và mắc cài: Nên chọn loại nào?",
  "summary": "So sánh ưu nhược điểm về thẩm mỹ, thời gian điều trị và khả năng vệ sinh giữa khay trong suốt và niềng răng mắc cài.",
  "min": 5,
  "pic": "nieng-rang",
  "source": [
   "American Association of Orthodontists",
   "https://aaoinfo.org/whats-trending/braces-vs-clear-aligners/"
  ],
  "body": [
   [
    "Niềng răng trong suốt Invisalign",
    [
     "Invisalign là một hệ thống khay chỉnh nha trong suốt. Khay được thiết kế theo từng giai đoạn và có thể tháo khi ăn hoặc vệ sinh răng. Người đeo cần tuân thủ thời lượng bác sĩ hướng dẫn, thường khoảng 22 giờ mỗi ngày, và thay khay đúng lịch."
    ]
   ],
   [
    "Niềng răng mắc cài kim loại và mắc cài sứ",
    [
     "Mắc cài được gắn cố định lên răng nên người điều trị không cần chủ động tháo lắp khí cụ mỗi ngày. Cần vệ sinh kỹ quanh mắc cài và hạn chế đồ cứng hoặc dính. Mức độ sai lệch, mục tiêu điều trị và thói quen sinh hoạt là những yếu tố giúp bác sĩ chọn phương án."
    ]
   ],
   [
    "Lời khuyên từ bác sĩ chỉnh nha",
    [
     "Hãy trao đổi với bác sĩ chỉnh nha về khả năng đeo khay đều đặn, cách vệ sinh, số lần tái khám và chi phí dự kiến. Cả hai phương án đều có thể cần hàm duy trì sau điều trị để giữ răng ở vị trí mới."
    ]
   ]
  ]
 },
 {
  "id": "rang-su-tham-my-nhung-dieu-can-biet",
  "group": "Tư vấn điều trị",
  "title": "Răng sứ thẩm mỹ là gì? Ưu điểm và lưu ý quan trọng",
  "summary": "Tìm hiểu các phương pháp phục hình răng sứ, trường hợp phù hợp và những lưu ý quan trọng trước khi lựa chọn.",
  "min": 4,
  "pic": "rang-su",
  "source": null,
  "body": [
   [
    "Răng sứ thẩm mỹ là gì?",
    [
     "Răng sứ thẩm mỹ là giải pháp phục hình sử dụng mão sứ được chế tác theo hình dáng và màu sắc tương thích với cung răng thật, giúp khôi phục lại thẩm mỹ và chức năng ăn nhai cho những răng bị sứt mẻ, nhiễm màu nặng hoặc đã điều trị tủy."
    ]
   ],
   [
    "Những trường hợp nên cân nhắc bọc răng sứ",
    [
     "Không phải trường hợp nào cũng cần mài răng bọc sứ. Bác sĩ thường chỉ định khi răng bị vỡ lớn không thể trám bền vững, răng sau chữa tủy dễ giòn vỡ, hoặc răng thưa/lệch nhẹ mà khách hàng muốn cải thiện trong thời gian ngắn."
    ]
   ],
   [
    "Lưu ý quan trọng trước khi thực hiện",
    [
     "Cần thăm khám tổng quát và chụp phim kiểm tra sức khỏe chân răng, tủy răng và mô nướu trước khi thực hiện. Việc lựa chọn vật liệu sứ có nguồn gốc rõ ràng và thao tác chuẩn xác sẽ giúp mão sứ khít sát viền nướu, hạn chế viêm nướu hay hôi miệng về sau."
    ]
   ]
  ]
 },
 {
  "id": "5-thoi-quen-cham-soc-rang-mieng-moi-ngay",
  "group": "Chăm sóc răng",
  "title": "5 thói quen chăm sóc răng miệng giúp răng luôn chắc khỏe",
  "summary": "Những hướng dẫn đơn giản về vệ sinh răng miệng, chế độ ăn uống và thăm khám định kỳ giúp bảo vệ nụ cười dài lâu.",
  "min": 3,
  "pic": "scale",
  "source": null,
  "body": [
   [
    "Chải răng đúng kỹ thuật 2 lần mỗi ngày",
    [
     "Nên sử dụng bàn chải lông mềm, đặt nghiêng góc 45 độ về phía viền nướu và chải nhẹ nhàng theo chuyển động tròn trong ít nhất 2 phút thay vì chải ngang quá mạnh gây mòn cổ răng."
    ]
   ],
   [
    "Làm sạch kẽ răng bằng chỉ nha khoa hoặc tăm nước",
    [
     "Bàn chải thông thường khó làm sạch triệt để vùng tiếp giáp giữa hai răng. Sử dụng chỉ nha khoa mỗi tối giúp loại bỏ mảng bám và ngăn ngừa sâu kẽ răng hiệu quả."
    ]
   ],
   [
    "Hạn chế thực phẩm nhiều đường, nước uống có gas",
    [
     "Sau khi dùng đồ ngọt hoặc thức uống có tính axit, nên súc miệng lại bằng nước lọc và đợi khoảng 30 phút trước khi chải răng để bảo vệ lớp men răng tự nhiên."
    ]
   ],
   [
    "Thay bàn chải định kỳ 3 tháng một lần",
    [
     "Lông bàn chải bị tòe sẽ giảm khả năng làm sạch và dễ gây tổn thương nướu lợi."
    ]
   ],
   [
    "Khám nha khoa và lấy cao răng mỗi 6 tháng",
    [
     "Thăm khám định kỳ giúp phát hiện sớm các dấu hiệu sâu răng, viêm nướu ngay từ giai đoạn đầu khi việc xử lý còn đơn giản."
    ]
   ]
  ]
 },
 {
  "id": "cach-giu-mau-rang-sau-khi-tay-trang",
  "group": "Chăm sóc răng",
  "title": "Cách giữ màu răng trắng sáng bền lâu sau khi tẩy trắng",
  "summary": "48 giờ đầu sau tẩy trắng là giai đoạn vàng quyết định độ bền màu. Lưu ngay danh sách thực phẩm nên ăn và cần tránh.",
  "min": 3,
  "pic": "tay-trang",
  "source": null,
  "body": [
   [
    "Chế độ ăn trắng trong 48 giờ đầu",
    [
     "Ngay sau khi tẩy trắng, các ống ngà còn mở nhẹ nên rất dễ bắt màu. Hãy ưu tiên thực phẩm sáng màu như cơm trắng, cháo, thịt gà, cá, sữa tươi và nước lọc trong 2 ngày đầu."
    ]
   ],
   [
    "Hạn chế đồ uống sẫm màu và hút thuốc",
    [
     "Tránh cà phê, trà đặc, rượu vang đỏ, nước ngọt có màu, cà ri hoặc nước tương đậm. Nếu cần dùng đồ uống có màu sau đó, hãy dùng ống hút và súc miệng ngay bằng nước lọc."
    ]
   ],
   [
    "Duy trì vệ sinh và đánh bóng định kỳ",
    [
     "Kết hợp kem đánh răng chống ê buốt dịu nhẹ và lấy cao răng định kỳ 6 tháng/lần giúp duy trì sắc răng sáng khỏe lâu hơn."
    ]
   ]
  ]
 },
 {
  "id": "huong-dan-ve-sinh-rang-khi-dang-nieng",
  "group": "Chăm sóc răng",
  "title": "Hướng dẫn vệ sinh răng miệng đúng cách khi đang niềng răng",
  "summary": "Mắc cài và dây cung dễ giữ lại thức ăn thừa gây sâu răng, viêm lợi. Các bước làm sạch bạn có thể làm mỗi ngày.",
  "min": 4,
  "pic": "braces",
  "source": null,
  "body": [
   [
    "Dùng bàn chải rãnh và bàn chải kẽ chuyên dụng",
    [
     "Chải kỹ phía trên, phía dưới mắc cài và luồn bàn chải kẽ qua từng khe dây cung để loại bỏ mảng bám tích tụ quanh chân mắc cài."
    ]
   ],
   [
    "Kết hợp máy tăm nước sau mỗi bữa ăn",
    [
     "Tia nước áp lực nhẹ giúp đẩy sạch vụn thức ăn ở những góc khuất sâu bên trong mà bàn chải khó tiếp cận, đồng thời massage mô nướu khỏe mạnh hơn."
    ]
   ],
   [
    "Chọn thực phẩm mềm, cắt nhỏ khi ăn",
    [
     "Hạn chế đồ quá cứng, dai hoặc dính như kẹo kéo, đá viên để tránh bung mắc cài và cong dây cung làm kéo dài thời gian niềng."
    ]
   ]
  ]
 },
 {
  "id": "cham-soc-rang-su-ben-dep-hon-15-nam",
  "group": "Chăm sóc răng",
  "title": "Cách chăm sóc răng sứ bền đẹp",
  "summary": "Răng toàn sứ có độ cứng cao nhưng vẫn cần chế độ chăm sóc nướu và lực ăn nhai hợp lý để duy trì tuổi thọ tối đa.",
  "min": 4,
  "pic": "crown",
  "source": null,
  "body": [
   [
    "Phân bổ lực nhai đều hai bên hàm",
    [
     "Không dùng răng sứ để cắn nắp chai, nhai xương cứng hay cắn đá lạnh. Ăn nhai cân đối hai bên giúp mão sứ và cùi răng thật bên trong ổn định lâu dài."
    ]
   ],
   [
    "Làm sạch sát đường viền nướu mỗi ngày",
    [
     "Đường tiếp giáp giữa mão sứ và nướu là nơi dễ đọng mảng bám nhất. Chải răng mềm kết hợp chỉ nha khoa hoặc tăm nước giúp nướu luôn hồng hào, ôm khít thân sứ."
    ]
   ],
   [
    "Tái khám kiểm tra khớp cắn định kỳ",
    [
     "Kiểm tra định kỳ mỗi 6 tháng giúp bác sĩ đánh giá độ khít sát, vệ sinh cao răng nhẹ nhàng và xử lý sớm nếu có thói quen nghiến răng khi ngủ."
    ]
   ]
  ]
 },
 {
  "id": "viem-nuou-va-cach-phong-ngua-som",
  "group": "Bệnh lý răng miệng",
  "title": "Dấu hiệu nhận biết viêm nướu và cách phòng ngừa sớm",
  "summary": "Chảy máu chân răng khi chải răng là dấu hiệu cảnh báo sớm của viêm nướu mà nhiều người thường bỏ qua.",
  "min": 4,
  "pic": "tong-quat",
  "source": null,
  "body": [
   [
    "Biểu hiện thường gặp của viêm nướu",
    [
     "Nướu chuyển từ màu hồng nhạt sang đỏ sẫm, sưng nhẹ, dễ chảy máu khi chải răng hoặc ăn nhai đồ cứng, kèm theo hơi thở có mùi khó chịu."
    ]
   ],
   [
    "Hướng xử lý kịp thời",
    [
     "Lấy cao răng siêu âm định kỳ để loại bỏ ổ vi khuẩn bám dọc viền nướu kết hợp chải răng đúng cách thường giúp mô nướu phục hồi trước khi tiến triển thành viêm nha chu."
    ]
   ]
  ]
 },
 {
  "id": "rang-khon-moc-lech-khi-nao-can-nho",
  "group": "Bệnh lý răng miệng",
  "title": "Răng khôn mọc lệch, mọc ngầm: Khi nào cần nhổ?",
  "summary": "Nhận biết sớm các biến chứng nguy hiểm do răng khôn đâm ngang răng số 7.",
  "min": 4,
  "pic": "wisdom",
  "source": null,
  "body": [
   [
    "Dấu hiệu răng khôn đang gây biến chứng",
    [
     "Đau âm ỉ hoặc sưng đỏ vùng góc hàm tái đi tái lại, khó há miệng, hôi miệng do thức ăn kẹt dưới lợi trùm là những biểu hiện điển hình của răng khôn mọc lệch."
    ]
   ],
   [
    "Vì sao không nên chần chừ khi răng khôn đâm răng số 7?",
    [
     "Răng khôn mọc nghiêng sẽ tạo khe giắt thức ăn gây sâu mặt xa răng hàm số 7 – chiếc răng ăn nhai chủ lực. Nếu để muộn, khách hàng có nguy cơ phải điều trị tủy hoặc mất cả răng số 7."
    ]
   ],
   [
    "Nhổ răng khôn với Piezotome",
    [
     "Chụp phim CT Cone Beam 3D xác định vị trí dây thần kinh kết hợp nhổ răng bằng sóng siêu âm Piezotome giúp hạn chế chảy máu và giảm sưng."
    ]
   ]
  ]
 },
 {
  "id": "sau-rang-va-viem-tuy-dau-hieu-canh-bao",
  "group": "Bệnh lý răng miệng",
  "title": "Sâu răng tiến triển thành viêm tủy: Đừng đợi đau nhức mới đi khám",
  "summary": "Hiểu rõ 3 giai đoạn từ sâu men răng nhẹ đến viêm tủy cấp để điều trị kịp thời, giữ lại răng thật.",
  "min": 4,
  "pic": "filling",
  "source": null,
  "body": [
   [
    "Giai đoạn sâu men – sâu ngà (dễ điều trị nhất)",
    [
     "Răng xuất hiện đốm trắng đục hoặc lỗ đen nhỏ, chỉ hơi ê nhẹ khi ăn đồ ngọt hoặc uống nước lạnh. Lúc này bác sĩ chỉ cần làm sạch và hàn trám thẩm mỹ trong 15 – 20 phút."
    ]
   ],
   [
    "Giai đoạn viêm tủy răng",
    [
     "Khi lỗ sâu lan vào buồng tủy, cơn đau xuất hiện tự phát, nhức giật từng cơn và thường dữ dội hơn về đêm. Nếu không điều trị tủy sớm, vi khuẩn sẽ lan xuống vùng chóp gây áp-xe xương hàm."
    ]
   ],
   [
    "Chẩn đoán bằng X-quang kỹ thuật số",
    [
     "Chụp phim X-quang Sensor kỹ thuật số giúp phát hiện sớm các lỗ sâu kẽ ẩn giữa hai răng trước khi có triệu chứng đau nhức rõ rệt."
    ]
   ]
  ]
 },
 {
  "id": "viem-nha-chu-nguyen-nhan-gay-lung-lay-rang",
  "group": "Bệnh lý răng miệng",
  "title": "Viêm nha chu: Nguyên nhân thầm lặng gây tụt lợi và lung lay răng",
  "summary": "Khác với viêm nướu thông thường, viêm nha chu phá hủy xương ổ răng nâng đỡ khiến răng lung lay và có thể rụng sớm nếu không kiểm soát.",
  "min": 5,
  "pic": "scale",
  "source": null,
  "body": [
   [
    "Viêm nha chu hình thành như thế nào?",
    [
     "Cao răng tích tụ lâu ngày dưới viền nướu tạo thành các túi nha chu chứa đầy vi khuẩn, gây viêm mạn tính làm tụt nướu, lộ chân răng và tiêu dần xương ổ răng."
    ]
   ],
   [
    "Dấu hiệu cần đi khám ngay",
    [
     "Nướu sưng đỏ dễ chảy máu kéo dài, hơi thở có mùi hôi dai dẳng, răng trông dài hơn do tụt lợi, kẽ răng thưa dần hoặc cảm giác răng lung lay nhẹ khi ăn nhai."
    ]
   ],
   [
    "Điều trị nha chu",
    [
     "Bác sĩ tiến hành cạo vôi siêu âm trên và dưới nướu, xử lý mặt gốc răng kết hợp hướng dẫn chăm sóc tại nhà giúp kiểm soát tiến trình tiêu xương và bảo tồn tối đa răng thật."
    ]
   ]
  ]
 }
]
