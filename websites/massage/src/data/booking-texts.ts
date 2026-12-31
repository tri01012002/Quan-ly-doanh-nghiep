import { SITE_PHONE_DISPLAY } from "@/data/site-config";
import type { LangCode } from "@/types/spa";

interface Texts {
  consent: string;
  consentLink: string;
  consentNeeded: string;
  loadingTimes: string;
  liveTimes: string;
  askTimes: string;
  noTimes: string;
  timeGone: string;
  offline: string;
  tooMany: string;
  bookedTitle: string;
  bookedText: string;
  requestTitle: string;
  requestText: string;
  code: string;
}

const P = SITE_PHONE_DISPLAY;

export const BOOKING_TEXTS: Record<LangCode, Texts> = {
  vi: {
    consent: "Tôi đồng ý để Danama Spa dùng thông tin này để liên hệ và phục vụ lịch hẹn, theo",
    consentLink: "chính sách bảo mật",
    consentNeeded: "Vui lòng đánh dấu đồng ý để chúng tôi được liên hệ với bạn.",
    loadingTimes: "Đang xem giờ còn trống…",
    liveTimes: "Các giờ dưới đây còn trống, đặt xong là giữ chỗ ngay.",
    askTimes: "Chọn giờ bạn muốn. Lễ tân sẽ liên hệ để xác nhận.",
    noTimes: "Ngày này không còn giờ phù hợp. Vui lòng chọn ngày khác.",
    timeGone: "Giờ này vừa có người đặt. Vui lòng chọn giờ khác.",
    offline: `Chưa gửi được yêu cầu. Vui lòng thử lại hoặc gọi ${P}.`,
    tooMany: `Bạn đã gửi nhiều lần. Vui lòng đợi vài phút hoặc gọi ${P}.`,
    bookedTitle: "Đã giữ chỗ cho bạn",
    bookedText: "Lịch hẹn đã có trong hệ thống của Danama Spa. Vui lòng đến trước giờ hẹn 10 phút.",
    requestTitle: "Đã nhận yêu cầu của bạn",
    requestText: "Giờ này chưa được giữ. Lễ tân Danama Spa sẽ liên hệ để xác nhận lịch hẹn.",
    code: "Mã đặt lịch",
  },
  en: {
    consent: "I agree that Danama Spa may use these details to contact me and handle my visit, as described in the",
    consentLink: "privacy policy",
    consentNeeded: "Please tick the box so that we may contact you.",
    loadingTimes: "Checking free times…",
    liveTimes: "These times are free. Your place is held as soon as you book.",
    askTimes: "Choose the time you would like. Our front desk will contact you to confirm.",
    noTimes: "No suitable time is left on this day. Please choose another day.",
    timeGone: "Someone has just taken this time. Please choose another one.",
    offline: `Your request could not be sent. Please try again or call ${P}.`,
    tooMany: `You have sent this several times. Please wait a few minutes or call ${P}.`,
    bookedTitle: "Your place is booked",
    bookedText: "Your visit is in Danama Spa's schedule. Please arrive 10 minutes early.",
    requestTitle: "We have received your request",
    requestText: "The time is not held yet. Our front desk will contact you to confirm.",
    code: "Booking code",
  },
  ko: {
    consent: "다낭 Danama Spa가 연락 및 예약 진행을 위해 이 정보를 사용하는 데 동의합니다. 자세한 내용:",
    consentLink: "개인정보 처리방침",
    consentNeeded: "연락드릴 수 있도록 동의란에 체크해 주세요.",
    loadingTimes: "예약 가능한 시간을 확인하는 중…",
    liveTimes: "아래 시간은 예약 가능하며, 예약 즉시 자리가 확보됩니다.",
    askTimes: "원하시는 시간을 선택해 주세요. 리셉션에서 연락드려 확정해 드립니다.",
    noTimes: "이 날짜에는 가능한 시간이 없습니다. 다른 날짜를 선택해 주세요.",
    timeGone: "방금 다른 고객이 예약한 시간입니다. 다른 시간을 선택해 주세요.",
    offline: `요청을 보내지 못했습니다. 다시 시도하시거나 ${P}로 전화해 주세요.`,
    tooMany: `여러 번 전송하셨습니다. 몇 분 후 다시 시도하시거나 ${P}로 전화해 주세요.`,
    bookedTitle: "예약이 완료되었습니다",
    bookedText: "Danama Spa 일정에 예약이 등록되었습니다. 예약 시간 10분 전에 도착해 주세요.",
    requestTitle: "요청이 접수되었습니다",
    requestText: "아직 시간이 확정되지 않았습니다. 리셉션에서 연락드려 확정해 드리겠습니다.",
    code: "예약 번호",
  },
  zh: {
    consent: "我同意 Danama Spa 使用这些资料与我联系并安排到店服务，详见",
    consentLink: "隐私政策",
    consentNeeded: "请勾选同意，以便我们与您联系。",
    loadingTimes: "正在查询可预约时段…",
    liveTimes: "以下时段可预约，提交后立即为您保留。",
    askTimes: "请选择希望的时间，前台将与您联系确认。",
    noTimes: "这一天已没有合适的时段，请选择其他日期。",
    timeGone: "此时段刚被预约，请选择其他时间。",
    offline: `无法提交，请重试或致电 ${P}。`,
    tooMany: `您已多次提交，请稍候几分钟或致电 ${P}。`,
    bookedTitle: "已为您保留时段",
    bookedText: "您的预约已登记于 Danama Spa。请提前 10 分钟到达。",
    requestTitle: "已收到您的需求",
    requestText: "时段尚未保留，前台将与您联系确认。",
    code: "预约编号",
  },
  ja: {
    consent: "Danama Spaがご連絡とご予約対応のためにこの情報を利用することに同意します。詳細：",
    consentLink: "プライバシーポリシー",
    consentNeeded: "ご連絡のため、同意欄にチェックを入れてください。",
    loadingTimes: "空き時間を確認しています…",
    liveTimes: "以下の時間は空いています。予約するとすぐに確保されます。",
    askTimes: "ご希望の時間をお選びください。受付よりご連絡して確定します。",
    noTimes: "この日はご案内できる時間がありません。別の日をお選びください。",
    timeGone: "この時間は先ほど予約されました。別の時間をお選びください。",
    offline: `送信できませんでした。もう一度お試しいただくか、${P}へお電話ください。`,
    tooMany: `複数回送信されています。数分お待ちいただくか、${P}へお電話ください。`,
    bookedTitle: "ご予約が確定しました",
    bookedText: "Danama Spaの予定に登録されました。10分前にお越しください。",
    requestTitle: "リクエストを受け付けました",
    requestText: "お時間はまだ確保されていません。受付よりご連絡して確定いたします。",
    code: "予約番号",
  },
  ru: {
    consent: "Я согласен(на), чтобы Danama Spa использовал эти данные для связи и организации визита. Подробнее:",
    consentLink: "политика конфиденциальности",
    consentNeeded: "Отметьте согласие, чтобы мы могли связаться с вами.",
    loadingTimes: "Проверяем свободное время…",
    liveTimes: "Это время свободно. Место закрепляется сразу после записи.",
    askTimes: "Выберите желаемое время. Администратор свяжется с вами для подтверждения.",
    noTimes: "На этот день подходящего времени нет. Выберите другой день.",
    timeGone: "Это время только что заняли. Выберите другое.",
    offline: `Не удалось отправить заявку. Попробуйте ещё раз или позвоните ${P}.`,
    tooMany: `Вы отправили заявку несколько раз. Подождите несколько минут или позвоните ${P}.`,
    bookedTitle: "Вы записаны",
    bookedText: "Визит внесён в расписание Danama Spa. Пожалуйста, приходите на 10 минут раньше.",
    requestTitle: "Мы получили вашу заявку",
    requestText: "Время пока не закреплено. Администратор свяжется с вами для подтверждения.",
    code: "Номер записи",
  },
};
